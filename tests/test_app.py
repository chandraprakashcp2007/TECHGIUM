"""Serial link, live sessions, API, evidence report and assistant contract."""

import itertools
import math
import re
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from healthhalo import batteryc, pipeline, report
from healthhalo.assistant_contract import (
    AssistantRequest,
    AssistantResponse,
    PolicyViolation,
    render,
)
from healthhalo.live import BASELINE, Session
from healthhalo.schema import HealthAssessment
from healthhalo.serial_link import FAULTS, LineError, Reading, checksum, decode, encode, mock_bench
from healthhalo.server import create_app
from healthhalo.service import Service
from tests.conftest import sign_in

CELL = {"cell": "G10C1", "rpt": 1}
STUCK = CELL | {"family": "F03", "level": 5}

# --- serial protocol ------------------------------------------------------------------------


def test_line_round_trip():
    r = Reading("uno-1", 7, 1750, 3.3012, -0.0331, math.nan)
    line = encode(r)
    assert line.startswith("$HH1,uno-1,7,1750,3301.20,-33.10,NA,-*")
    back = decode(line + "\r\n")
    assert (back.device, back.seq, back.ms, back.flag) == ("uno-1", 7, 1750, "-")
    assert (back.voltage_v, back.current_a) == pytest.approx((3.3012, -0.0331))
    assert math.isnan(back.temperature_c)


def test_checksum_by_hand():
    assert checksum("AB") == "03"


@pytest.mark.parametrize(
    "text",
    ["", "hello", "$HH1,a,1,2,3,4,NA,-", "$HH1,a,1,2,3,4,NA*00", "\ufffd\ufffd", "$" + "9" * 500],
)
def test_malformed_lines(text):
    with pytest.raises(LineError) as e:
        decode(text)
    assert e.value.kind == "malformed"


@pytest.mark.parametrize("value", ["nan", "inf", "1e5", "--1", "0x10"])
def test_odd_numbers_are_malformed_even_with_a_good_checksum(value):
    body = f"HH1,a,1,2,{value},4,NA,-"
    with pytest.raises(LineError) as e:
        decode(f"${body}*{checksum(body)}")
    assert e.value.kind == "malformed"


def test_any_single_changed_character_is_caught():
    line = encode(Reading("uno-1", 7, 1750, 3.3, 0.033, 27.0))
    for k in range(len(line)):
        with pytest.raises(LineError):
            decode(line[:k] + ("7" if line[k] != "7" else "8") + line[k + 1 :])


# --- live sessions --------------------------------------------------------------------------


def bench(lines=()):
    s = Session("mock", "SYNTHETIC", iter(lines), lambda tel: {"findings": []}, bench=True)
    return s


def feed(session, n, start=0, volts=3.3):
    rng = np.random.default_rng(0)
    for k in range(start, start + n):
        v = volts + rng.normal(0, 0.001)
        session.feed(encode(Reading("d", k, k * 250, v, v / 100, math.nan)))


def test_healthy_bench_stays_quiet():
    s = bench()
    feed(s, 400)
    snap = s.snapshot(0)
    assert snap["baseline_ready"] and not snap["active"] and not snap["events"]


@pytest.mark.parametrize("fault", FAULTS)
def test_injected_fault_is_detected(fault):
    s = bench()
    feed(s, BASELINE + 40)
    s.inject(fault)
    feed(s, 80, start=BASELINE + 40)
    snap = s.snapshot(0)
    assert snap["active"] and snap["detection_latency_s"] >= 0
    s.inject(None)
    feed(s, 60, start=BASELINE + 120)
    assert not s.snapshot(0)["active"]


def test_link_errors_are_counted_and_nothing_is_filled_in():
    s = bench()
    good = [encode(Reading("d", k, k * 250, 3.3, 0.033, math.nan)) for k in range(20)]
    for line in (*good[:5], "garbage", good[5][:-1] + "0" if good[5][-1] != "0" else good[5][:-1]
                 + "1", *good[8:12], good[0]):  # fmt: skip
        s.feed(line)
    snap = s.snapshot(0)
    link = snap["link"]
    assert (link["malformed"], link["checksum"], link["lost"], link["restarts"]) == (1, 1, 3, 1)
    assert snap["count"] == 1  # a restart clears old samples


def test_broken_source_reports_an_error():
    def lines():
        yield encode(Reading("d", 0, 0, 3.3, 0.033, math.nan))
        raise OSError("cable removed")

    s = bench(lines())
    s.start()
    s._thread.join(5)
    assert s.snapshot(0)["state"] == "error" and "cable removed" in s.error


def test_mock_bench_is_repeatable_and_damages_some_lines():
    a, b = (list(itertools.islice(mock_bench(1, realtime=False), 2000)) for _ in "ab")
    assert a == b
    s = bench()
    for line in a:
        s.feed(line)
    assert s.counts["lost"] > 0 and s.counts["malformed"] + s.counts["checksum"] > 0


# --- API ------------------------------------------------------------------------------------


def test_status_and_lists(client):
    status = client.get("/api/status").json()
    assert (status["cells"], status["records"], status["problem"]) == (24, 119, "")
    assert len(client.get("/api/cells").json()) == 24
    assert len(client.get("/api/families").json()) == len(batteryc.FAMILIES)
    assert client.get("/api/experiments").json()[0]["experiment_id"] == "E02"
    assert client.get("/api/experiments/E04").status_code == 503
    assert client.get("/").status_code == client.get("/app.js").status_code == 200


def test_assessment_contract(client):
    d = client.get("/api/assess", params=CELL).json()
    a = HealthAssessment.model_validate(d["assessment"])
    assert d["decision"] == "NORMAL" and a.estimates[0].lower < a.estimates[0].upper
    assert d["simulated_fault"] is None and d["clean_telemetry"] is None
    assert "laboratory_reference" in d


def test_rejected_prediction_never_leaves_the_service(client, service, fitted):
    r = service.record(**CELL)
    tel = batteryc.corrupt(r.telemetry, "F03", 5, np.random.default_rng(0)).telemetry
    hidden = pipeline.assess(service.bundles["G10C1"], tel, service.gate)
    assert hidden.value is not None and hidden.verdict.decision == "ABSTAIN"
    body = client.get("/api/assess", params=STUCK)
    html = client.get("/api/report", params=STUCK).text
    d = body.json()
    assert d["assessment"]["estimates"] == [] and "laboratory_reference" not in d
    for secret in (hidden.value, hidden.half_width):
        assert f"{secret:.6f}"[:7] not in body.text
        assert f"{secret:.1%}" not in html


@pytest.mark.parametrize(
    ("change", "code"),
    [({"cell": "nope"}, 404), ({"rpt": 999}, 404), ({"level": 6}, 422), ({"family": "F99"}, 422),
     ({"cell": "<script>"}, 404)],
)  # fmt: skip
def test_bad_requests(client, change, code):
    assert client.get("/api/assess", params=CELL | change).status_code == code


def test_other_websites_cannot_command_or_read(client):
    evil = {"origin": "http://evil.example"}
    assert client.post("/api/live/stop", headers=evil).status_code == 403
    assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 400
    csp = client.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in csp


def test_live_api(client):
    assert client.get("/api/live").json()["kind"] is None
    assert client.post("/api/live/inject", json={"fault": "gain"}).status_code == 409
    for body in ({"kind": "serial"}, {"kind": "serial", "port": "C:/x"}, {"kind": "x"}):
        assert client.post("/api/live/start", json=body).status_code == 422
    assert client.post("/api/live/start", json={"kind": "mock"}).status_code == 200
    for _ in range(40):
        d = client.get("/api/live").json()
        if d["count"]:
            break
        time.sleep(0.05)
    assert d["label"].startswith("SYNTHETIC") and d["assessment"]["decision"] == "ABSTAIN"
    assert d["assessment"]["assessment"]["estimates"] == []
    client.post("/api/live/stop")
    assert client.get("/api/live").json()["state"] == "stopped"


def test_replay_gives_an_estimate_only_after_the_window(service):
    r = service.record(**CELL)
    from healthhalo.serial_link import replay

    s = Session("replay", "Replay", iter(()), lambda t: service.payload(t, "G10C1", "x"), False)
    lines = list(replay(r.telemetry, "replay-G10C1", 100, realtime=False))
    for line in lines[: len(lines) // 2]:
        s.feed(line)
    assert s.snapshot(0)["assessment"]["decision"] == "ABSTAIN"
    for line in lines[len(lines) // 2 :]:
        s.feed(line)
    assert s.snapshot(0)["assessment"]["assessment"]["estimates"]


def test_missing_results_are_explained(tmp_path, settings):
    with TestClient(create_app(Service(tmp_path, tmp_path), settings)) as c:
        sign_in(c)
        assert "README" in c.get("/api/status").json()["problem"]
        reply = c.get("/api/assess", params=CELL)
        assert reply.status_code == 503 and "README" in reply.json()["detail"]
        assert c.get("/api/cells").json() == []


# --- evidence report ------------------------------------------------------------------------


def test_report_contents(client):
    d = client.get("/api/assess", params=CELL).json()
    reply = client.get("/api/report", params=CELL | {"download": True})
    e = d["assessment"]["estimates"][0]
    for text in (f"{e['value']:.1%}", f"{e['lower']:.1%} to {e['upper']:.1%}", "G10C1", "ISU-ILCC",
                 d["assessment"]["provenance"]["run_id"], "Evidence grade", "Limitations",
                 "not an official or accredited battery certificate"):  # fmt: skip
        assert text in reply.text
    assert "attachment" in reply.headers["content-disposition"]
    assert not re.search(r"<script|src=|https?://", reply.text)


def test_report_of_an_abstention(client):
    html = client.get("/api/report", params=STUCK).text
    assert "No reliable estimate is available" in html and "Simulated fault" in html
    assert "prediction interval:" not in html


def test_report_escapes_text_and_fingerprint_detects_edits(service):
    d = service.assess_record("G10C1", 1, "F01", 0, 0)
    mark = report.digest(d)
    assert mark in report.render(d)
    d["cell"] = "<script>alert(1)</script>"
    assert "<script" not in report.render(d) and report.digest(d) != mark


# --- assistant contract ---------------------------------------------------------------------


def ask(service, **params):
    d = service.assess_record(**{"cell": "G10C1", "rpt": 1, "family": "F03", "level": 0,
                                 "seed": 0} | params)  # fmt: skip
    a = HealthAssessment.model_validate(d["assessment"])
    return AssistantRequest(question="How is it?", assessment=a)


def test_assistant_fills_numbers_from_facts(service):
    request = ask(service)
    status = request.assessment.status
    text = render(request, AssistantResponse(text="SOH is {fact:soh.value}.", status=status))
    assert text == f"SOH is {request.assessment.estimates[0].value:.1%} of rated."


@pytest.mark.parametrize("text", ["It is 91%.", "It is ninety percent.", "It is ٩١.", "½ left",
                                  "Use {fact:rul.value}"])  # fmt: skip
def test_assistant_cannot_invent_numbers(service, text):
    request = ask(service)
    with pytest.raises(PolicyViolation):
        render(request, AssistantResponse(text=text, status=request.assessment.status))


def test_assistant_abstains_with_the_gate(service):
    request = ask(service, level=5)
    text = render(request, AssistantResponse(text="Please retest.", status="ABSTAINED"))
    assert text.startswith("No reliable estimate is available.")
    for bad in (AssistantResponse(text="{fact:soh.value}", status="ABSTAINED"),
                AssistantResponse(text="It is fine.", status="ISSUED")):  # fmt: skip
        with pytest.raises(PolicyViolation):
            render(request, bad)


# --- calibration tool and experiment E15 ------------------------------------------------------


def test_calibration_recovers_a_known_gain_and_offset(tmp_path, capsys):
    from healthhalo.cli import main

    rows = ["quantity,reference,sensor,reference_uncertainty"]
    rows += [f"current_ma,{x * 1.02 - 0.3},{x},0.01" for x in (5, 15, 30, 45)]
    path = tmp_path / "points.csv"
    path.write_text("\n".join(rows))
    main(["calibrate", "--file", str(path)])
    text = capsys.readouterr().out
    assert "AMP_GAIN = 1.020000, AMP_OFFSET_MA = -0.3000" in text and "k = 2: 0.020" in text
    for bad in (rows[:3], [rows[0], *["current_ma,1,1,0"] * 4], [rows[0], "watts,1,1,0"],
                [rows[0], *rows[1:4], "current_ma,nan,3,0"], ["a,b", "1,2"]):  # fmt: skip
        path.write_text("\n".join(bad))
        with pytest.raises(SystemExit):
            main(["calibrate", "--file", str(path)])


def test_reference_tests_are_never_scored():
    """E15 adapts on the first k tests and predicts only the later ones."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).parents[1] / "experiments" / "E15_external_failure" / "run.py"
    spec = importlib.util.spec_from_file_location("e15", path)
    e15 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e15)
    truth = np.array([1.0, 0.9, 0.8, 0.7])
    model = type("M", (), {"predict": lambda _, x: (x[:, 0], None)})()
    shifted, halved = (truth - 0.3)[:, None], (truth / 2)[:, None]
    for method, x in (("linear_shifted", shifted), ("linear_scaled", halved)):
        assert e15.adapt(method, model, model, x, truth, 1) == pytest.approx(truth[1:])
        later = truth.copy()
        later[1:] = 9  # later truths must not matter
        assert e15.adapt(method, model, model, x, later, 1) == pytest.approx(truth[1:])
    assert e15.adapt("last_capacity", model, model, shifted, truth, 2) == pytest.approx([0.9, 0.9])
