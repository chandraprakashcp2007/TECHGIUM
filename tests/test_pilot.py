"""Data, splits, corruption, detection, uncertainty and gate."""

import json
import shutil

import numpy as np
import pytest

from healthhalo import batteryc, isu, pipeline
from healthhalo.fetch import BudgetExceeded, RangeFile, select
from healthhalo.gate import Decision, GateConfig, Grade, decide, to_assessment
from healthhalo.models import group_conformal_quantile
from healthhalo.quality import Finding
from healthhalo.schema import Status
from healthhalo.telemetry import Telemetry, window_features
from tests.conftest import BROKEN, SKIPPED

CHANGED = {"F01": "vi", "F02": "tvi", "F13": "tvi", "F14": "t"}


def clean_record(fitted, cell="G10C1", rpt=1):
    return next(r for r in fitted.records if (r.cell_id, r.rpt) == (cell, rpt))


def bundle_for(fitted, cell):
    return next(b for b in fitted.bundles if cell in b.test_cells)


# --- download -------------------------------------------------------------------------------


def test_download_refuses_to_pass_its_budget(monkeypatch):
    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return b"x"

    monkeypatch.setattr(RangeFile, "_open", lambda *_: Reply())
    f = RangeFile("http://unused.invalid", 100)
    f._get(0, 98)
    with pytest.raises(BudgetExceeded):
        f._get(0, 0)


def test_download_retries_are_charged(monkeypatch):
    calls = []

    def fail(self, start, end):
        calls.append(end)
        raise ConnectionError

    monkeypatch.setattr("healthhalo.fetch.time.sleep", lambda _: None)
    monkeypatch.setattr(RangeFile, "_open", fail)
    with pytest.raises((ConnectionError, BudgetExceeded)):
        RangeFile("http://unused.invalid", 100)
    assert len(calls) == 4


def test_selection_takes_one_cell_per_condition_and_repeats():
    from zipfile import ZipInfo

    members = [ZipInfo(f"RPT_json/Release 1.0/G{g}C{c}.json") for g in range(1, 9) for c in (1, 2)]
    names = [m.filename for m in select(members, 5, 7)]
    assert names == [m.filename for m in select(members[::-1], 5, 7)]
    assert len({n.split("/")[-1].split("C")[0] for n in names}) == 5


# --- loading --------------------------------------------------------------------------------


def test_loader_round_trip_and_defects(fitted, raw):
    records = fitted.records
    keys = {(r.cell_id, r.rpt) for r in records}
    assert len(records) == 24 * 5 - 1 and SKIPPED not in keys
    assert [(r.cell_id, r.rpt) for r in records if r.quarantine] == [BROKEN]
    direct = isu.parse_cell(raw / "G10C1.json")
    loaded = [r for r in records if r.cell_id == "G10C1"]
    for a, b in zip(direct, loaded, strict=True):
        assert a.soh == pytest.approx(b.soh)
        np.testing.assert_array_equal(a.telemetry.v, b.telemetry.v)
    assert loaded[2].days == 14


def test_changed_raw_file_is_refused(raw, tmp_path):
    copy = tmp_path / "raw"
    shutil.copytree(raw, copy)
    with (copy / "G1C1.json").open("a") as f:
        f.write(" ")
    with pytest.raises(ValueError, match="changed since download"):
        isu.prepare(copy, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_inconsistent_file_is_refused(raw, tmp_path):
    data = json.loads(json.loads((raw / "G1C1.json").read_text()))
    data["capacity_discharge_C_5"].pop()
    (tmp_path / "G1C1.json").write_text(json.dumps(json.dumps(data)))
    with pytest.raises(ValueError, match="inconsistent"):
        isu.parse_cell(tmp_path / "G1C1.json")


# --- splits and leakage ---------------------------------------------------------------------


def test_folds_separate_cells_and_test_each_once(fitted):
    tested = []
    for s in fitted.splits:
        parts = {k: set(v) for k, v in s.splits.items()}
        assert [len(parts[k]) for k in ("train", "calibration", "test")] == [10, 10, 4]
        assert len(set().union(*parts.values())) == 24
        tested += parts["test"]
    assert len(tested) == len(set(tested)) == 24
    assert fitted.splits == pipeline.folds(fitted.records)


def test_test_labels_and_signals_cannot_change_the_fit(fitted):
    from dataclasses import replace

    split = fitted.splits[0]
    test = set(split.splits["test"])
    altered = [
        replace(r, soh=0.1, telemetry=Telemetry(r.telemetry.t, r.telemetry.v + 1, r.telemetry.i))
        if r.cell_id in test
        else r
        for r in fitted.records
    ]
    assert pipeline.fit(altered, split, fitted.config).to_dict() == fitted.bundles[0].to_dict()


def test_features_ignore_everything_after_the_window(fitted):
    tel = clean_record(fitted).telemetry
    end = int(np.argmax(tel.v <= 3.6)) + 1
    changed = tel.i.copy()
    changed[end:] *= 9
    np.testing.assert_array_equal(
        window_features(tel, 0.25), window_features(Telemetry(tel.t, tel.v, changed), 0.25)
    )


def test_window_charge_matches_hand_calculation():
    t = np.linspace(0, 3600, 3601)
    tel = Telemetry(t, 4.1 - 0.6 * t / 3600, np.full(3601, -0.125))
    # 0.4 V of a 0.6 V/h slope at 0.125 A, over 0.25 Ah
    assert window_features(tel, 0.25) == pytest.approx([0.125 * 0.4 / 0.6 / 3 / 0.25] * 3)
    short = Telemetry(t[:1500], tel.v[:1500], tel.i[:1500])
    assert window_features(short, 0.25) is None


# --- corruption -----------------------------------------------------------------------------


def same(a, b):
    return len(a) == len(b) and np.array_equal(a, b, equal_nan=True)


@pytest.mark.parametrize("family", batteryc.FAMILIES)
def test_corruption_is_repeatable_and_touches_only_its_channel(fitted, family):
    tel = clean_record(fitted).telemetry
    before = [x.copy() for x in (tel.t, tel.v, tel.i)]
    a, b = (batteryc.corrupt(tel, family, 5, np.random.default_rng(3)).telemetry for _ in "ab")
    changed = "".join(k for k in "tvi" if not same(getattr(a, k), getattr(tel, k)))
    assert changed == CHANGED.get(family, family[-1].lower() if family[-1] in "VI" else "v")
    assert all(same(getattr(a, k), getattr(b, k)) for k in "tvi")
    for x, y in zip(before, (tel.t, tel.v, tel.i), strict=True):
        np.testing.assert_array_equal(x, y)
    assert batteryc.corrupt(tel, family, 0, np.random.default_rng(3)).telemetry is tel


def test_sourced_levels_name_a_source():
    for f in batteryc.FAMILIES.values():
        assert bool(f.sourced_levels) == bool(f.source)
        assert len(f.levels) == 5


# --- detection ------------------------------------------------------------------------------


def checks_for(fitted, family, level=5, **config):
    r = clean_record(fitted)
    tel = batteryc.corrupt(r.telemetry, family, level, np.random.default_rng(1)).telemetry
    o = pipeline.assess(bundle_for(fitted, r.cell_id), tel, GateConfig(**config))
    return {f.check for f in o.findings}, o


@pytest.mark.parametrize(
    ("family", "check"),
    [("F01", "missing"), ("F02", "gap"), ("F03", "stuck"), ("F08V", "noise_v"),
     ("F08I", "noise_i"), ("F09V", "jump_v"), ("F13", "interval"), ("F14", "timestamps"),
     ("F15V", "jump_v"), ("F15I", "jump_i")],
)  # fmt: skip
def test_fault_is_found_by_the_expected_check(fitted, family, check):
    found, o = checks_for(fitted, family)
    assert check in found and o.verdict.decision is not Decision.NORMAL


def test_current_gain_needs_the_reference(fitted):
    """Records the main negative finding: a pure gain error is invisible without a reference."""
    base, o = checks_for(fitted, "F05I")
    assert not base
    with_reference, o = checks_for(fitted, "F05I", use_current_reference=True)
    assert "level_i" in with_reference and o.verdict.decision is Decision.ABSTAIN


def test_clean_records_pass_and_the_broken_record_abstains(fitted):
    decisions = {
        (r.cell_id, r.rpt): pipeline.assess(
            bundle_for(fitted, r.cell_id), r.telemetry, fitted.config
        ).verdict.decision
        for r in fitted.records
    }
    assert decisions.pop(BROKEN) is Decision.ABSTAIN
    # Some rejections are expected: limits come from other cells.
    assert np.mean([d is Decision.NORMAL for d in decisions.values()]) > 0.8


# --- prediction and uncertainty -------------------------------------------------------------


def test_model_beats_the_mean_on_held_out_cells(fitted):
    error, baseline = [], []
    for s, b in zip(fitted.splits, fitted.bundles, strict=True):
        parts = pipeline.split_records(fitted.records, s)
        mean = np.mean([r.soh for r in parts["train"]])
        for r in parts["test"]:
            if not r.quarantine:
                o = pipeline.assess(b, r.telemetry, fitted.config)
                error.append(abs(o.value - r.soh))
                baseline.append(abs(mean - r.soh))
    assert np.mean(error) < 0.5 * np.mean(baseline)


def test_bundle_survives_json(fitted):
    b = fitted.bundles[0]
    copy = pipeline.Bundle.from_dict(json.loads(json.dumps(b.to_dict())))
    tel = clean_record(fitted).telemetry
    assert pipeline.assess(copy, tel, fitted.config) == pipeline.assess(b, tel, fitted.config)


def test_conformal_quantile_by_hand():
    scores, cells = np.arange(1.0, 10.0), np.arange(9)
    assert group_conformal_quantile(scores, cells, 0.9) == 9  # rank ceil(0.9 * 10)
    assert group_conformal_quantile(scores, cells, 0.8) == 8
    assert group_conformal_quantile(scores[:8], cells[:8], 0.9) == np.inf  # too few cells
    # a cell with many records does not count more than the others
    many = np.concatenate([np.full(1000, 100.0), scores])
    groups = np.concatenate([np.full(1000, 99), cells])
    assert group_conformal_quantile(many, groups, 0.8) == 9


def test_conformal_coverage_on_exchangeable_cells():
    rng, hits = np.random.default_rng(0), []
    for _ in range(2000):
        cell = rng.normal(0, 1, 11)
        scores = np.abs(cell[:, None] + rng.normal(0, 0.5, (11, 5)))
        q = group_conformal_quantile(scores[:10].ravel(), np.repeat(np.arange(10), 5), 0.8)
        hits.append(np.mean(scores[10] <= q))
    assert 0.79 < np.mean(hits) < 0.90


# --- gate -----------------------------------------------------------------------------------

OK = {"in_scope": True, "window_covered": True, "half_width": 0.1, "findings": []}


@pytest.mark.parametrize(
    ("change", "decision", "grade"),
    [
        ({}, "NORMAL", "B"),
        ({"externally_validated": True}, "NORMAL", "A"),
        ({"half_width": 0.15}, "NORMAL", "B"),
        ({"half_width": 0.1501}, "ABSTAIN", "D"),
        ({"half_width": float("inf")}, "ABSTAIN", "D"),
        ({"half_width": float("nan")}, "ABSTAIN", "D"),
        ({"window_covered": False}, "ABSTAIN", "D"),
        ({"in_scope": False}, "ABSTAIN", "D"),
        ({"findings": [Finding("gap", 9, 5, "WARNING", 0)]}, "WARNING", "C"),
        ({"findings": [Finding("gap", 99, 5, "ABSTAIN", 0)]}, "ABSTAIN", "D"),
    ],
)
def test_gate(change, decision, grade):
    v = decide(**OK | change, config=GateConfig())
    assert (v.decision, v.grade) == (Decision(decision), Grade(grade))
    assert bool(v.reasons) == (decision != "NORMAL")


def test_abstention_drops_the_number():
    verdict = decide(**OK | {"window_covered": False}, config=GateConfig())
    a = to_assessment(
        verdict, battery_id="x", value=0.8765, half_width=0.1, coverage=0.9,
        provenance={"method": "m", "method_version": "1", "dataset_id": "d", "run_id": "r"},
    )  # fmt: skip
    assert a.status is Status.ABSTAINED and not a.estimates
    assert "8765" not in a.model_dump_json()


def test_missing_values_warn_then_abstain(fitted):
    r = clean_record(fitted)
    b = bundle_for(fitted, r.cell_id)

    def decision(share):
        v = r.telemetry.v.copy()
        v[:: round(1 / share)] = np.nan
        o = pipeline.assess(b, Telemetry(r.telemetry.t, v, r.telemetry.i), fitted.config)
        return next(f.severity for f in o.findings if f.check == "missing")

    assert (decision(0.05), decision(0.5)) == ("WARNING", "ABSTAIN")


def test_empty_and_dead_signals_abstain(fitted):
    b = fitted.bundles[0]
    t = np.arange(100.0)
    for tel in (Telemetry(t[:0], t[:0], t[:0]), Telemetry(t[:1], t[:1], t[:1]),
                Telemetry(t, t * np.nan, t * np.nan), Telemetry(t, t * 0, t * 0)):  # fmt: skip
        o = pipeline.assess(b, tel, fitted.config)
        assert o.verdict.decision is Decision.ABSTAIN and o.value is None
