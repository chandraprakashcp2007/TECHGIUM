"""Providers, status reports, contacts, battery rules, coherence, logging. No outside service is used."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from healthhalo import batteries, calce, coherence, providers
from healthhalo.alerts import AlertConfig, Alerts
from healthhalo.auth import COUNTRY_CODES, Auth, AuthError
from healthhalo.db import MIGRATIONS, Database
from healthhalo.live import LOG_HEADER, Session
from healthhalo.providers import (
    DeliveryError,
    Exotel,
    Msg91,
    Receipt,
    channels,
    parse_status,
    twilio_signature,
)
from healthhalo.serial_link import mock_bench
from healthhalo.server import create_app
from healthhalo.settings import Settings
from tests.conftest import make_db

PHONE, OTHER = "+919876543210", "+919876500000"


class Phone:
    """A provider that accepts everything, like a real one, and remembers it."""

    simulated = False

    def __init__(self):
        self.sent, self.fail = [], False

    def send(self, to, text, language, code=None):
        if self.fail:
            raise DeliveryError("down")
        self.sent.append(SimpleNamespace(to=to, text=text, language=language, code=code))
        return Receipt("ACCEPTED", "ok", f"ref-{id(self)}-{len(self.sent)}")


@pytest.fixture
def web():
    """A local server standing in for a provider's address."""
    seen, reply = [], {"status": 200, "body": b'{"type": "success", "message": "req-1"}'}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["content-length"]))
            seen.append((self.path, dict(self.headers), body))
            self.send_response(reply["status"])
            self.end_headers()
            self.wfile.write(reply["body"])

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(url=f"http://127.0.0.1:{server.server_port}", seen=seen, reply=reply)
    server.shutdown()


def production(tmp_path, **extra):
    env = {"HEALTHHALO_SECRET_KEY": Fernet.generate_key().decode(),
           "HEALTHHALO_PUBLIC_URL": "https://battery.example.org"} | extra  # fmt: skip
    return Settings(mode="production", data_dir=tmp_path / "prod", env=env)


@pytest.fixture
def world(tmp_path):
    clock = SimpleNamespace(now=1000.0)
    db = make_db(tmp_path / "a.db")
    phone = Phone()
    auth = Auth(db, production(tmp_path), phone)
    first = auth.register("asha", "a-long-test-phrase", "+91", PHONE[3:])
    auth.verify(first["challenge"], phone.sent[-1].code)
    call = Phone()
    alerts = Alerts(db, auth, {"sms": phone, "call": call, "email": phone}, AlertConfig.load(),
                    lambda: clock.now)  # fmt: skip
    user = db.one("SELECT * FROM users")
    phone.sent.clear()
    yield SimpleNamespace(
        db=db, auth=auth, alerts=alerts, sms=phone, call=call, clock=clock, user=user
    )
    db.close()


# --- SMS and call providers -----------------------------------------------------------------


def test_msg91_sends_the_approved_template_and_reads_the_reply(web, monkeypatch):
    monkeypatch.setattr(Msg91, "URL", web.url + "/api/v5/flow")
    p = Msg91("secret-key", "code-template", "alert-template")
    r = p.send(PHONE, "ignored text", "en", code="123456")
    path, headers, body = web.seen[0]
    assert (path, headers["Authkey"]) == ("/api/v5/flow", "secret-key")
    assert json.loads(body) == {"template_id": "code-template",
                                "recipients": [{"mobiles": "919876543210", "otp": "123456"}]}  # fmt: skip
    assert (r.status, r.reference) == ("ACCEPTED", "req-1")
    p.send(PHONE, "battery alert", "ta")
    assert json.loads(web.seen[1][2])["template_id"] == "alert-template"


@pytest.mark.parametrize(("status", "body"), [
    (200, b'{"type": "error", "message": "secret-key invalid"}'), (401, b"secret-key"),
    (200, b"not json"), (200, b"[]")])  # fmt: skip
def test_msg91_failure_is_an_error_without_secrets(web, monkeypatch, status, body):
    monkeypatch.setattr(Msg91, "URL", web.url)
    web.reply.update(status=status, body=body)
    with pytest.raises(DeliveryError) as e:
        Msg91("secret-key", "t").send(PHONE, "x", "en", code="123456")
    assert "secret-key" not in str(e.value) and "123456" not in str(e.value)


def test_indian_providers_refuse_other_countries_and_missing_templates():
    with pytest.raises(DeliveryError, match="Indian"):
        Msg91("k", "t").send("+6591234567", "x", "en", code="1")
    with pytest.raises(DeliveryError, match="alert template"):
        Msg91("k", "t").send(PHONE, "x", "en")
    with pytest.raises(DeliveryError, match="Indian"):
        Exotel("s", "k", "t", "c", {"en": "1", "ta": "2"}).send("+6591234567", "x", "en")


def test_exotel_uses_the_tamil_flow_and_asks_for_a_status_report(monkeypatch):
    calls = []
    monkeypatch.setattr(providers, "_post", lambda *a: calls.append(a) or {"Call": {"Sid": "c1"}})
    p = Exotel("acc", "key", "token", "0801", {"en": "11", "ta": "22"}, callback="https://x/cb")
    assert p.send(PHONE, "t", "ta").reference == "c1"
    url, form, user, password = calls[0]
    assert url == "https://api.exotel.com/v1/Accounts/acc/Calls/connect.json"
    assert (user, password) == ("key", "token")
    assert form["Url"].endswith("/acc/exoml/start_voice/22") and form["From"] == PHONE
    assert form["StatusCallback"] == "https://x/cb"
    monkeypatch.setattr(providers, "_post", lambda *a: {"RestException": {"Message": "no"}})
    with pytest.raises(DeliveryError):
        p.send(PHONE, "t", "en")


def test_providers_are_chosen_from_settings(tmp_path):
    msg91 = {"HEALTHHALO_MSG91_KEY": "k", "HEALTHHALO_MSG91_CODE_TEMPLATE": "t"}
    exotel = {
        f"HEALTHHALO_EXOTEL_{k}": k for k in ("SID", "KEY", "TOKEN", "CALLER", "FLOW_EN", "FLOW_TA")
    }
    key = lambda name: "hook-" + name  # noqa: E731
    out = channels(production(tmp_path, **msg91, **exotel), key)
    assert type(out["sms"]) is Msg91 and type(out["call"]).__name__ == "Unavailable"
    out = channels(production(tmp_path, **exotel, HEALTHHALO_CALLS="1"), key)
    assert type(out["call"]) is Exotel
    assert out["call"].callback == "https://battery.example.org/api/webhooks/exotel?key=hook-exotel"
    demo = Settings(data_dir=tmp_path, env=msg91 | exotel | {"HEALTHHALO_CALLS": "1"})
    assert all(c.simulated for c in channels(demo, key).values())


def test_daily_code_limit_protects_the_bill(tmp_path):
    db = make_db(tmp_path / "a.db")
    auth = Auth(db, production(tmp_path, HEALTHHALO_CODES_PER_DAY="2"), Phone())
    for k in range(2):
        auth.register(f"user{k}", "a-long-test-phrase", "+91", f"987654321{k}")
    with pytest.raises(AuthError, match="today"):
        auth.register("user3", "a-long-test-phrase", "+91", "9876543213")
    assert len(auth.sms.sent) == 2
    db.close()


def test_contact_invitations_count_towards_the_daily_limit(tmp_path):
    db = make_db(tmp_path / "a.db")
    auth = Auth(db, production(tmp_path, HEALTHHALO_CODES_PER_DAY="2"), Phone())
    auth.register("asha", "a-long-test-phrase", "+91", "9876543210")
    user = db.one("SELECT id FROM users")["id"]
    auth.add_contact(user, "Ravi", "+91", "9876500001", "ta")
    with pytest.raises(AuthError, match="today"):
        auth.add_contact(user, "Mala", "+91", "9876500002", "ta")
    assert len(auth.sms.sent) == 2
    db.close()


def test_sign_up_form_offers_exactly_the_supported_countries():
    page = (providers.__file__).replace("providers.py", "web/session.js")
    text = open(page, encoding="utf-8").read()  # noqa: SIM115
    listed = re.findall(r'\["(\+\d+)"', text.split("const COUNTRIES")[1].split(";")[0])
    assert set(listed) == set(COUNTRY_CODES)


# --- status reports -------------------------------------------------------------------------


def test_status_formats():
    form = "application/x-www-form-urlencoded"
    assert parse_status("exotel", form, b"CallSid=c1&Status=no-answer")[1] == [("c1", "NO ANSWER")]
    assert parse_status("twilio", form, b"MessageSid=m1&MessageStatus=delivered")[1] == [
        ("m1", "DELIVERED")
    ]
    body = {"requestId": "r1", "report": [{"number": "91", "status": "1", "desc": "DELIVERED"}]}
    assert parse_status("msg91", "application/json", json.dumps(body).encode())[1] == [
        ("r1", "DELIVERED")
    ]
    assert parse_status("exotel", form, b"CallSid=c1&Status=in-progress")[1] == []
    for bad in (b"[]", b"{", b'"x"'):
        with pytest.raises(ValueError):
            parse_status("msg91", "application/json", bad)


def test_twilio_signature_matches_the_published_example():
    """From Twilio's security documentation."""
    form = {"CallSid": "CA1234567890ABCDE", "Caller": "+14158675309", "Digits": "1234",
            "From": "+14158675309", "To": "+18005551212"}  # fmt: skip
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    assert twilio_signature("12345", url, form) == "RSOYDt4T1cUTdK1PDd93/VVr8B8="


def allow(world, **consent):
    world.auth.preferences(world.user["id"], "ta", consent)


def raise_critical(world):
    return world.alerts.raise_("limit", "CRITICAL", origin="HARDWARE", battery="b", evidence={})


def state(world, channel):
    return world.db.one("SELECT * FROM deliveries WHERE channel = ?", channel)


def test_accepted_is_not_delivered_until_the_provider_says_so(world):
    allow(world, sms=True)
    raise_critical(world)
    d = state(world, "sms")
    assert d["status"] == "ACCEPTED"
    assert world.alerts.report(d["reference"], "DELIVERED")
    assert state(world, "sms")["status"] == "DELIVERED"
    assert not world.alerts.report(d["reference"], "FAILED")  # late and repeated reports
    assert state(world, "sms")["status"] == "DELIVERED"
    assert not world.alerts.report("unknown", "DELIVERED")


def test_unanswered_call_is_repeated_then_given_up(world):
    allow(world, call=True)
    raise_critical(world)
    world.clock.now += 121
    world.alerts.tick()
    for n in range(1, 4):
        assert len(world.call.sent) == n
        world.alerts.report(state(world, "call")["reference"], "NO ANSWER")
        world.alerts.tick()
        assert len(world.call.sent) == n  # not at once
        world.clock.now += 500
        world.alerts.tick()
    assert (len(world.call.sent), state(world, "call")["status"]) == (3, "NO ANSWER")


# --- emergency contacts ---------------------------------------------------------------------


def invite(world, phone=OTHER):
    out = world.auth.add_contact(world.user["id"], "Ravi", "+91", phone[3:], "ta")
    assert "demo_code" not in out
    return out["id"], world.sms.sent[-1].code


def test_contact_is_never_called_before_giving_the_code(world):
    ident, code = invite(world)
    raise_critical(world)
    world.clock.now += 121
    world.alerts.tick()
    assert not world.call.sent
    with pytest.raises(AuthError):
        world.auth.confirm_contact(
            world.user["id"], ident, "000000" if code != "000000" else "1" * 6
        )
    with pytest.raises(AuthError):
        world.auth.confirm_contact(world.user["id"] + 1, ident, code)  # another account
    world.auth.confirm_contact(world.user["id"], ident, code)
    world.clock.now += 700
    raise_critical(world)
    world.clock.now += 121
    world.alerts.tick()
    assert [c.to for c in world.call.sent] == [OTHER]
    assert re.search("[\u0b80-\u0bff]", world.call.sent[0].text)


def test_contact_code_stops_after_five_tries(world):
    ident, code = invite(world)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        with pytest.raises(AuthError):
            world.auth.confirm_contact(world.user["id"], ident, wrong)
    with pytest.raises(AuthError):
        world.auth.confirm_contact(world.user["id"], ident, code)


def test_contact_who_opts_out_is_never_contacted_again(world):
    ident, code = invite(world)
    world.auth.confirm_contact(world.user["id"], ident, code)
    raise_critical(world)
    world.call.fail = True
    world.clock.now += 121
    world.alerts.tick()  # the call is now waiting for another try
    token = world.auth.stop_token(ident)
    assert not world.auth.stop_contact(token[:-1] + ("0" if token[-1] != "0" else "1"))
    assert not world.auth.stop_contact("x-1") and not world.auth.stop_contact("")
    assert world.auth.stop_contact(token)
    world.call.fail = False
    world.clock.now += 500
    world.alerts.tick()
    assert not world.call.sent and state(world, f"contact:{ident}")["status"] == "SKIPPED"
    with pytest.raises(AuthError, match="asked not"):
        invite(world)


def test_contact_who_is_no_longer_confirmed_is_not_called(world):
    ident, code = invite(world)
    world.auth.confirm_contact(world.user["id"], ident, code)
    raise_critical(world)
    world.call.fail = True
    world.clock.now += 121
    world.alerts.tick()  # the call is now waiting for another try
    world.db.run("UPDATE contacts SET confirmed_at = NULL WHERE id = ?", ident)
    world.call.fail = False
    world.clock.now += 500
    world.alerts.tick()
    assert not world.call.sent and state(world, f"contact:{ident}")["status"] == "SKIPPED"


def test_one_person_is_not_flooded_with_invitations(world):
    for _ in range(3):
        invite(world)
    with pytest.raises(AuthError):
        invite(world)
    assert len(world.sms.sent) == 3


def test_contact_limits(world):
    for k in range(3):
        invite(world, f"+91987650000{k}")
    with pytest.raises(AuthError, match="At most 3"):
        invite(world, "+919876500009")
    with pytest.raises(AuthError, match="another person"):
        invite(world, PHONE)


# --- through the web interface ----------------------------------------------------------------


def test_contact_routes_and_stop_page(client):
    body = {"name": "<b>Ravi</b>", "country": "+91", "phone": OTHER[3:], "language": "ta"}
    made = client.post("/api/contacts", json=body).json()
    assert made["delivery"] == "SIMULATED"
    assert client.post(
        f"/api/contacts/{made['id']}/confirm", json={"code": made["demo_code"]}
    ).json() == {"ok": True}
    row = client.get("/api/contacts").json()[0]
    assert row["confirmed"] and OTHER[3:] not in json.dumps(row)
    page = client.get(row["stop_link"])
    assert page.status_code == 200 and client.get("/api/contacts").json()  # opening changes nothing
    client.cookies.clear()
    assert "Done" in client.post(row["stop_link"]).text
    assert client.post("/stop/1-abc").status_code == 404


def test_webhooks_need_their_secret(service, tmp_path):
    token = {"HEALTHHALO_TWILIO_TOKEN": "12345"}
    settings = production(tmp_path, **token)
    with TestClient(create_app(service, settings)) as c:
        hub = c.app.state.hub
        form = {"CallSid": "c1", "Status": "completed"}
        assert c.post("/api/webhooks/exotel", data=form).status_code == 403
        assert c.post("/api/webhooks/exotel?key=wrong", data=form).status_code == 403
        assert (
            c.post(
                f"/api/webhooks/exotel?key={hub.auth.webhook_key('msg91')}", data=form
            ).status_code
            == 403
        )
        key = hub.auth.webhook_key("exotel")
        assert c.post(f"/api/webhooks/exotel?key={key}", data=form).text == "ok"
        assert c.post("/api/webhooks/msg91", json={"requestId": "x", "status": "1"},
                      headers={"x-webhook-key": hub.auth.webhook_key("msg91")}).text == "ok"  # fmt: skip
        assert c.post("/api/webhooks/twilio", data=form).status_code == 403
        good = twilio_signature("12345", "https://battery.example.org/api/webhooks/twilio", form)
        assert (
            c.post("/api/webhooks/twilio", data=form, headers={"x-twilio-signature": good}).text
            == "ok"
        )
        assert c.post("/api/webhooks/twilio", data=form | {"Status": "failed"},
                      headers={"x-twilio-signature": good}).status_code == 403  # fmt: skip
        assert c.post(f"/api/webhooks/exotel?key={key}", content=b"\xff\xfe").status_code == 422
        assert c.post("/api/webhooks/other", data=form).status_code == 422
    service.session = None


def test_twilio_webhook_is_closed_without_a_token(service, tmp_path):
    with TestClient(create_app(service, production(tmp_path))) as c:
        form = {"CallSid": "c1", "Status": "completed"}
        sig = twilio_signature("", "https://battery.example.org/api/webhooks/twilio", form)
        assert (
            c.post(
                "/api/webhooks/twilio", data=form, headers={"x-twilio-signature": sig}
            ).status_code
            == 403
        )


def test_old_database_is_upgraded_without_losing_anything(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(f"{MIGRATIONS[0]} PRAGMA user_version=1;"
                      "INSERT INTO users (username, password_hash, phone_enc, phone_mac, phone_hint, role,"
                      " created_at) VALUES ('asha', 'h', x'00', 'm', '10', 'admin', 1);"
                      "INSERT INTO alerts (event_key, kind, severity, origin, battery, evidence, created_at,"
                      " last_seen) VALUES ('k', 'test', 'INFO', 'TEST', 'b', '{}', 1, 1);"
                      "INSERT INTO deliveries (alert_id, user_id, channel, status, mode, consent, at)"
                      " VALUES (1, 1, 'sms', 'SIMULATED', 'DEMO', 1, 1);")  # fmt: skip
    old.close()
    db = Database(path)
    assert db.one("SELECT username FROM users")["username"] == "asha"
    assert db.one("SELECT * FROM deliveries")["reference"] == ""
    assert db.one("PRAGMA user_version")["user_version"] == len(MIGRATIONS)
    db.close()


# --- battery rules ----------------------------------------------------------------------------


def test_only_the_validated_battery_is_accepted():
    known = batteries.load()
    refused = {b.id: batteries.refusals(b, known.model_scope) for b in known.batteries}
    assert refused.pop("ISU-502030") == []
    assert refused and all(refused.values())
    twin = known.get("ISU-502030").model_copy(update={"status": "not validated"})
    assert batteries.refusals(twin, known.model_scope)  # the same numbers are not enough
    for change in ({"chemistry": "LFP/graphite"}, {"rated_ah": 2.0}):  # each one is enough
        other = known.get("ISU-502030").model_copy(update=change)
        assert len(batteries.refusals(other, known.model_scope)) == 1


def test_unsupported_battery_gets_no_number(service, monkeypatch):
    cell, rpt = next(iter(service.records))
    assert service.assess_record(cell, rpt, "F01", 0, 0)["assessment"]["estimates"]
    monkeypatch.setattr(service, "refusals", ["other chemistry"])
    a = service.assess_record(cell, rpt, "F01", 0, 0)
    assert a["decision"] == "ABSTAIN" and not a["assessment"]["estimates"]


def test_battery_and_coherence_routes(client, service):
    listed = client.get("/api/batteries").json()
    assert [b["id"] for b in listed["batteries"] if not b["refusals"]] == ["ISU-502030"]
    cell = next(iter(service.records))[0]
    assert client.get(f"/api/coherence/{cell}").json()["battery"] == cell
    assert client.get("/api/coherence/nope").status_code == 404
    p = client.get(f"/api/passport/{cell}").json()
    assert p["configuration"]["chemistry"] == "NMC/graphite" and "coherence" in p


# --- coherence --------------------------------------------------------------------------------


def row(rpt, value, half=0.05, days=None):
    return {
        "rpt": rpt,
        "days": rpt * 7.0 if days is None else days,
        "estimate": value,
        "half_width": half,
    }


def test_coherence_rules():
    fine = [row(0, 1.0), row(1, 0.97), row(2, None), row(3, 1.02), row(4, 0.93)]
    a = coherence.audit(fine)
    assert (a["status"], a["judged"], a["withheld"]) == ("CONSISTENT", 4, 1)
    rise = coherence.audit([row(0, 0.80), row(1, 0.89), row(2, 0.98)])  # each step alone is allowed
    assert [(p["rpt"], p["rule"]) for p in rise["problems"]] == [(2, "rise")]
    assert coherence.audit([row(0, 1.0), row(1, 0.85)])["problems"][0]["rule"] == "drop"
    assert coherence.audit([row(0, 1.0), row(1, 1.0, days=0.0)])["problems"][0]["rule"] == "order"
    assert coherence.audit([row(0, 1.0), row(1, None)])["status"] == "NOT AVAILABLE"


# --- bench recording ----------------------------------------------------------------------------


def test_real_device_readings_are_logged_with_both_clocks(tmp_path):
    lines = mock_bench(realtime=False)
    s = Session("serial", "x", iter([]), lambda tel: {}, bench=True, log=tmp_path / "r" / "a.csv")
    while len(s.readings) < 50:
        s.feed(next(lines))
    text = (tmp_path / "r" / "a.csv").read_text(encoding="utf-8")
    assert text == s.csv() and text.startswith(LOG_HEADER) and text.count("\n") == 51
    s.received = [100 + 0.25 * k for k in range(50)]
    assert s.clock()["drift_percent"] is None  # too short to say
    s.received = [100 + 2.5 * k for k in range(50)]
    device = (s.readings[-1].ms - s.readings[0].ms) / 1000
    assert s.clock()["drift_percent"] == pytest.approx(100 * (device / 122.5 - 1), abs=0.01)


def test_recording_download(client):
    assert client.get("/api/live/recording").status_code == 409
    client.post("/api/live/start", json={"kind": "mock"})
    import time

    for _ in range(50):
        if client.get("/api/live").json()["count"] >= 2:
            break
        time.sleep(0.1)
    r = client.get("/api/live/recording")
    assert r.status_code == 200 and "synthetic" in r.headers["content-disposition"]
    client.post("/api/live/stop", json={})


# --- CALCE loader -----------------------------------------------------------------------------


def test_calce_loader_counts_repeats_once(tmp_path):
    import zipfile

    def block(start, amps, v0, v1, n=125):
        v = np.linspace(v0, v1, n)
        return [
            f"{start + k}\t8\t3\t3\t0\t1\t2\t2\t{v[k]:.0f}\t{amps}\t20\t0\t0\t0\t0"
            for k in range(n)
        ]

    head = ["Time\tStatus code\tStatus category\tStatus color\tPgm code\tPgm step\tPgm para\tPgm cycle\tmV\tmA\t"
            "Temperature\tDuration\tCharge count\tDischarge count\tCapacity"]  # fmt: skip
    first = head + block(0, 550, 3000, 4200) + block(200, -550, 4150, 2700)
    more = (
        first
        + block(400, 550, 3000, 4200)
        + block(600, -550, 3900, 2700)
        + block(800, 550, 3000, 4200)
    )
    more += (
        block(1000, -1100, 4150, 2700)
        + block(1200, 550, 3000, 4200)
        + block(1400, -550, 4150, 3700)
    )
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("CS2_8/CS2_8_1_20_10.txt", "\n".join(more))
        z.writestr("CS2_8/CS2_8_1_19_10.txt", "\n".join(first))
    runs, dropped = calce.discharges(tmp_path / "x.zip")
    assert [d for d, _, _ in runs] == ["2010-01-19"]
    assert runs[0][1] == pytest.approx(0.55 * 124 / 60, rel=1e-3)
    assert dropped == {"repeat of an earlier log": 1, "first sample already below 4.0 V": 1,
                       "not at C/2": 1, "not a full discharge": 1}  # fmt: skip


def test_receipt_of_a_code_is_tracked(world):
    d = world.db.one("SELECT * FROM challenges")
    assert d["delivery"] == "ACCEPTED" and world.alerts.report(d["reference"], "DELIVERED")
    assert world.db.one("SELECT * FROM challenges")["delivery"] == "DELIVERED"
