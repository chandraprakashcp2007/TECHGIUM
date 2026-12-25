import math
from datetime import UTC, datetime

import numpy as np
import pytest
from pydantic import ValidationError

from healthhalo import registry
from healthhalo.cli import main
from healthhalo.manifest import sha256
from healthhalo.schema import (
    CellMeta,
    Estimate,
    HealthAssessment,
    LabelDefinition,
    Provenance,
    Status,
    rul_labels,
)
from healthhalo.simulate import SynthConfig, discharge_capacity, generate, write
from healthhalo.splits import LeakageError, SplitManifest, check_split, split_by_condition

SMALL = SynthConfig(seed=1, n_conditions=4, cells_per_condition=3, weeks=16)
EOL80 = LabelDefinition(reference="rated", eol_fraction=0.8, measurement="C/5", source="test")
SOH = Estimate(quantity="SOH", unit="fraction", value=0.9, lower=0.85, upper=0.95,
               nominal_coverage=0.9, interval_semantics="marginal over test cells")  # fmt: skip
PROV = Provenance(method="m", method_version="1", dataset_id="SYN-v1", run_id="r",
                  issued_at=datetime(2026, 1, 1, tzinfo=UTC))  # fmt: skip


@pytest.fixture(scope="module")
def data():
    return generate(SMALL)


# --- splits -----------------------------------------------------------------


def test_split_keeps_conditions_whole_and_is_seeded(data):
    f = {"train": 0.5, "cal": 0.25, "test": 0.25}
    m = split_by_condition(data.cells, f, seed=3)
    assert m == split_by_condition(reversed(data.cells), f, seed=3)
    assert any(split_by_condition(data.cells, f, seed=s) != m for s in range(10))
    assert [len(v) for v in m.splits.values()] == [6, 3, 3]


def test_same_cell_in_two_splits_is_leakage(data):
    ids = tuple(c.cell_id for c in data.cells)
    with pytest.raises(LeakageError, match="cell"):
        check_split(SplitManifest(seed=0, splits={"train": ids, "test": ids[:1]}), data.cells)


def test_same_condition_in_two_splits_is_leakage(data):
    ids = tuple(c.cell_id for c in data.cells)
    with pytest.raises(LeakageError, match="condition"):
        check_split(SplitManifest(seed=0, splits={"train": ids[1:], "test": ids[:1]}), data.cells)


def test_unassigned_cell_empty_split_and_mixed_chemistry_are_rejected(data):
    ids = tuple(c.cell_id for c in data.cells)
    with pytest.raises(ValueError, match="not assigned"):
        check_split(SplitManifest(seed=0, splits={"train": ids[:3]}), data.cells)
    with pytest.raises(ValueError, match="empty"):
        split_by_condition(data.cells, {"train": 0.99, "test": 0.01}, seed=0)
    other = data.cells[0].model_copy(update={"chemistry": "LFP"})
    with pytest.raises(ValueError, match="chemistry"):
        check_split(SplitManifest(seed=0, splits={"train": ids}), [other, *data.cells[1:]])


# --- labels and metadata ----------------------------------------------------


def test_rul_first_crossing_ignores_later_recovery():
    r = rul_labels([0, 1, 2, 3], [1.0, 0.9, 0.79, 0.81], EOL80)
    assert [(x.at, x.value, x.censored) for x in r] == [(0, 2, False), (1, 1, False)]


def test_rul_is_censored_when_eol_not_reached():
    r = rul_labels([0, 5], [1.0, 0.9], EOL80)
    assert [(x.value, x.censored) for x in r] == [(5, True), (0, True)]


def test_label_definition_has_no_default_eol():
    with pytest.raises(ValidationError):
        LabelDefinition(reference="rated", measurement="C/5", source="x")


def test_unlabelled_synthetic_or_unsourced_real_cell_is_rejected():
    kw = dict(chemistry="NMC", condition_id="1", rated_capacity_ah=1.0)
    with pytest.raises(ValidationError, match="SYN-"):
        CellMeta(cell_id="G1C1", dataset_id="SYN-v1", is_synthetic=True, **kw)
    with pytest.raises(ValidationError, match="SYN-"):
        CellMeta(cell_id="SYN-1", dataset_id="ISU", is_synthetic=False, **kw)
    with pytest.raises(ValidationError, match="source_url"):
        CellMeta(cell_id="G1C1", dataset_id="ISU", is_synthetic=False, **kw)


# --- abstention contract ----------------------------------------------------


@pytest.mark.parametrize("status", [s for s in Status if s not in ("ISSUED", "LIMITED")])
def test_rejected_status_cannot_carry_a_number(status):
    kw = dict(battery_id="SYN-1", status=status, reasons=("r",), provenance=PROV)
    with pytest.raises(ValidationError, match="must not carry"):
        HealthAssessment(estimates=(SOH,), **kw)
    assert "0.9" not in HealthAssessment(**kw).model_dump_json(exclude={"provenance"})


def test_issued_needs_number_and_abstention_needs_reason():
    kw = dict(battery_id="SYN-1", provenance=PROV)
    HealthAssessment(status="ISSUED", estimates=(SOH,), **kw)
    with pytest.raises(ValidationError, match="requires at least one estimate"):
        HealthAssessment(status="ISSUED", **kw)
    with pytest.raises(ValidationError, match="requires a reason"):
        HealthAssessment(status="ABSTAINED", **kw)


@pytest.mark.parametrize("bad", [{"value": 0.99}, {"value": math.nan}, {"upper": math.inf}])
def test_malformed_interval_is_rejected(bad):
    with pytest.raises(ValidationError):
        Estimate(**(SOH.model_dump() | bad))


# --- synthetic data ---------------------------------------------------------


def test_label_noise_is_recoverable():
    cfg = SynthConfig(seed=5, n_conditions=40, cells_per_condition=5, weeks=40,
                      sample_interval_s=3000)  # fmt: skip
    d = generate(cfg)
    err = [m["discharge_capacity_ah"] - t["capacity_true_ah"]
           for m, t in zip(d.rpt, d.truth, strict=True)]  # fmt: skip
    assert len(err) == 2200
    # sd of the sample sd is sigma/sqrt(2n), about 1.5%; allow 5 of those
    assert np.std(err) == pytest.approx(cfg.label_noise_ah, rel=0.075)
    assert abs(np.mean(err)) < 5 * cfg.label_noise_ah / math.sqrt(len(err))


def test_physics_shape(data):
    assert discharge_capacity(0.25, 0.3, 0.125) < discharge_capacity(0.25, 0.1, 0.125) < 0.25
    for cell in data.cells:
        q = [r["capacity_true_ah"] for r in data.truth if r["cell_id"] == cell.cell_id]
        assert all(b < a for a, b in zip(q, q[1:], strict=False))
    v = np.array([r["voltage_v"] for r in data.timeseries])
    assert v.min() > 2.99 and v.max() < 4.21


def test_coulomb_count_matches_capacity(data):
    """Telemetry and labels describe the same discharge."""
    dt = SMALL.sample_interval_s
    for t in data.truth[:6]:
        i = [r["current_a"] for r in data.timeseries
             if (r["cell_id"], r["week"]) == (t["cell_id"], t["week"])]  # fmt: skip
        step = 0.125 * dt / 3600
        assert -sum(i) * dt / 3600 == pytest.approx(t["capacity_true_ah"], abs=1.5 * step)


def test_written_files_are_labelled_reproducible_and_never_overwritten(tmp_path, data):
    a, b = tmp_path / "a", tmp_path / "b"
    write(data, a)
    write(generate(SMALL), b)
    files = sorted(p.name for p in a.glob("*.csv"))
    assert len(files) == 5
    for name in files:
        assert name.startswith("SYNTHETIC_")
        lines = (a / name).read_text().splitlines()
        assert lines[0].startswith("data_origin,")
        assert all(x.startswith("SYNTHETIC,") for x in lines[1:])
        assert sha256(a / name) == sha256(b / name)
    assert "true" not in (a / "SYNTHETIC_rpt.csv").read_text().splitlines()[0]
    with pytest.raises(FileExistsError):
        write(data, a)


def test_different_seeds_differ(data):
    other = generate(SynthConfig(seed=2, n_conditions=4, cells_per_condition=3, weeks=16))
    assert other.rpt != data.rpt


# --- registry and CLI -------------------------------------------------------


def test_registry_only_approved_subsets_are_downloaded():
    entries = registry.load()
    assert {"ISU-ILCC", "UCONN-ILCC"} <= {e.id for e in entries}
    assert {e.id: e.download for e in entries if e.download != "none"} == {
        "ISU-ILCC": "subset", "ZHU-NCM": "subset", "CALCE-CS2": "subset"}  # fmt: skip
    assert [e.id for e in entries if e.approved_for_download] == [
        "ISU-ILCC",
        "ZHU-NCM",
        "CALCE-CS2",
    ]


def test_unsourced_fact_is_rejected():
    with pytest.raises(ValidationError, match="needs a source"):
        registry.Fact(value="CC BY 4.0")


def test_cli(tmp_path, capsys):
    assert main(["datasets"]) == 0
    assert "ISU-ILCC" in capsys.readouterr().out
    assert main(["synth", "--out", str(tmp_path / "s"), "--seed", "0"]) == 0
    assert "SYNTHETIC" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["synth", "--out", str(tmp_path / "s"), "--seed", "0"])
