"""What the dashboard can ask for. Nothing returned here contains a rejected prediction."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import yaml

from healthhalo import __version__, batteries, batteryc, isu
from healthhalo.gate import GRADE_MEANING, Decision, GateConfig, decide, to_assessment
from healthhalo.live import Event, Session
from healthhalo.manifest import ROOT
from healthhalo.pipeline import Bundle, assess
from healthhalo.quality import CHECKS
from healthhalo.serial_link import mock_bench, replay, serial_port
from healthhalo.telemetry import Telemetry

ARTIFACTS = ROOT / "artifacts"
GATE_FILE = ROOT / "config" / "gate.yaml"
LIMITATIONS = (
    "Research prototype. Not a certification, safety device or warranty assessment.",
    "Validated only on held-out cells from one laboratory dataset of 24 NMC/graphite cells.",
    "Intervals describe average coverage on clean records. They are not valid for faulty input.",
    "Current gain and bias faults can pass every check unless the true test current is known.",
    "No temperature channel exists in the source dataset.",
)


class NotReady(RuntimeError):
    """Data or experiment outputs are missing; the message says what to run."""


def load_gate(path: Path = GATE_FILE) -> GateConfig:
    return GateConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class Service:
    def __init__(self, artifacts: Path = ARTIFACTS, processed: Path = isu.PROCESSED):
        self.artifacts, self.processed = artifacts, processed
        self.gate = load_gate()
        self.battery = "ISU-502030"  # the configuration of every recorded cell in the dataset
        known = batteries.load()
        self.refusals = batteries.refusals(known.get(self.battery), known.model_scope)
        self.session: Session | None = None
        self.limits: dict = {}  # bench limits, set by the application
        self.on_event: Callable[[Session, Event], None] | None = None
        self.recordings: Path | None = None  # readings from a real device are saved here
        self.records: dict[tuple[str, int], isu.Record] = {}
        self.bundles: dict[str, Bundle] = {}
        self.run_id = self.model_version = ""
        self.problem = ""
        try:
            self._load()
        except (NotReady, FileNotFoundError) as e:
            self.problem = str(e)

    # --- experiment runs ----------------------------------------------------

    def runs(self) -> list[dict]:
        found = [json.loads(p.read_text(encoding="utf-8")) | {"folder": p.parent.name}
                 for p in self.artifacts.glob("*/manifest.json")]  # fmt: skip
        return sorted(found, key=lambda m: m["created_at"], reverse=True)

    def latest(self, experiment: str) -> tuple[dict, dict]:
        for m in self.runs():
            path = self.artifacts / m["folder"] / "metrics.json"
            if m["experiment_id"] == experiment and path.exists():
                return m, json.loads(path.read_text(encoding="utf-8"))
        raise NotReady(f"No {experiment} results. See README.md, section Reproduce.")

    def _load(self) -> None:
        manifest, _ = self.latest("E02")
        fitted = manifest["config"]
        for key in ("nominal_coverage", "warn_margin"):
            if fitted[key] != getattr(self.gate, key):
                raise NotReady(
                    f"{key} in config/gate.yaml differs from the fitted models. Run E02."
                )
        path = self.artifacts / manifest["folder"] / "bundles.json"
        for d in json.loads(path.read_text(encoding="utf-8")):
            bundle = Bundle.from_dict(d)
            self.bundles |= dict.fromkeys(bundle.test_cells, bundle)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
        self.run_id, self.model_version = manifest["run_id"], f"{__version__}+{digest}"
        self.records = {(r.cell_id, r.rpt): r for r in isu.load(self.processed)}

    def record(self, cell: str, rpt: int) -> isu.Record:
        if self.problem:
            raise NotReady(self.problem)
        return self.records[cell, rpt]

    def cells(self) -> list[dict]:
        out: dict[str, dict] = {}
        for r in self.records.values():
            c = out.setdefault(r.cell_id, {"cell": r.cell_id, "tests": []})
            c["tests"].append({"rpt": r.rpt, "days": round(r.days, 1), "defect": r.quarantine})
        return sorted(out.values(), key=lambda c: c["cell"])

    # --- assessment ---------------------------------------------------------

    def payload(self, tel: Telemetry, cell: str | None, dataset: str) -> dict:
        """Assess one recording. `cell` is None when the signal is not a validated battery test."""
        if cell is None or self.refusals:
            verdict = decide(in_scope=False, window_covered=False, half_width=float("inf"),
                             findings=[], config=self.gate)  # fmt: skip
            value = half = None
            findings = []
        else:
            o = assess(self.bundles[cell], tel, self.gate)
            value, half, findings, verdict = o.value, o.half_width, o.findings, o.verdict
        assessment = to_assessment(
            verdict,
            battery_id=cell or "none",
            value=value,
            half_width=half,
            coverage=self.gate.nominal_coverage,
            provenance={
                "method": "linear regression on partial-window charge",
                "method_version": self.model_version or __version__,
                "dataset_id": dataset,
                "run_id": self.run_id or "none",
            },
        )
        return {
            "assessment": assessment.model_dump(mode="json"),
            "decision": verdict.decision,
            "grade": verdict.grade,
            "grade_meaning": GRADE_MEANING[verdict.grade],
            "findings": [
                {"check": f.check, "label": CHECKS[f.check].label, "unit": CHECKS[f.check].unit,
                 "explains": CHECKS[f.check].explains, "statistic": f.statistic, "limit": f.limit,
                 "severity": f.severity, "detected_at_s": f.detected_at_s}
                for f in findings
            ],
            "checks_run": [c.label for c in CHECKS.values()
                           if cell and (self.gate.use_current_reference or not c.needs_reference)],
            "limitations": LIMITATIONS,
        }  # fmt: skip

    def assess_record(self, cell: str, rpt: int, family: str, level: int, seed: int) -> dict:
        r = self.record(cell, rpt)
        tel, onset = r.telemetry, None
        if level:
            made = batteryc.corrupt(tel, family, level, np.random.default_rng(seed))
            tel, onset = made.telemetry, made.onset_s
        out = self.payload(tel, cell, "ISU-ILCC")
        fault = None
        if level:
            f = batteryc.FAMILIES[family]
            fault = {"family": f.id, "name": f.name, "level": level, "size": f.levels[level - 1],
                     "unit": f.unit, "seed": seed, "onset_s": onset,
                     "sourced": level in f.sourced_levels}  # fmt: skip
        out |= {
            "cell": cell,
            "rpt": rpt,
            "days": round(r.days, 1),
            "simulated_fault": fault,
            "telemetry": columns(tel),
            "clean_telemetry": columns(r.telemetry) if level else None,
        }
        if out["decision"] != Decision.ABSTAIN:
            out["laboratory_reference"] = r.soh  # measured C/5 capacity, never a prediction
        return out

    # --- live ---------------------------------------------------------------

    def start_live(self, kind: str, *, cell: str, rpt: int, speed: float, port: str) -> None:
        if kind == "replay":
            r = self.record(cell, rpt)
            session = Session(
                kind, f"Replay of recorded cell {cell}, test {rpt}, at {speed:g}x speed",
                replay(r.telemetry, f"replay-{cell}", speed),
                lambda tel: self.payload(tel, cell, "ISU-ILCC"), bench=False,
            )  # fmt: skip
        else:
            mock = kind == "mock"
            session = Session(
                kind,
                "SYNTHETIC bench circuit (no hardware)" if mock else f"Arduino on {port}",
                mock_bench() if mock else serial_port(port),
                lambda tel: self.payload(tel, None, "SYN-BENCH" if mock else "BENCH"), bench=True,
                limits=self.limits,
                log=self.recordings / time.strftime("%Y%m%d-%H%M%S-bench.csv", time.gmtime())
                if self.recordings and not mock else None,
            )  # fmt: skip
        self.stop_live()

        def tell(event: Event) -> None:
            if self.on_event:
                self.on_event(session, event)

        session.on_event = tell
        self.session = session
        session.start()

    def stop_live(self) -> None:
        if self.session:
            self.session.stop()


def columns(tel: Telemetry) -> dict:
    def clean(x: np.ndarray) -> list:
        return [None if not np.isfinite(a) else round(float(a), 5) for a in x]

    return {"t": clean(tel.t), "v": clean(tel.v), "i": clean(tel.i)}
