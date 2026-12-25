"""History, RUL, TrustCore and passport views built on Service. No rejected number leaves here."""

from __future__ import annotations

import json
import math

import numpy as np

from healthhalo import batteries, coherence, isu, rootcause, rul, trust
from healthhalo.gate import Decision
from healthhalo.pipeline import assess
from healthhalo.quality import Finding
from healthhalo.risk import history_deviation
from healthhalo.service import NotReady, Service

RUL_MEANING = "Days of the same constant laboratory cycling until 80% of rated capacity."


class Insight:
    def __init__(self, service: Service):
        self.s = service
        self._history: dict[str, list[dict]] = {}
        self._rul: dict[str, rul.RulModel] = {}
        self._limit: dict[str, float] = {}
        self.rul_run = self.history_run = ""
        self._load()

    def _load(self) -> None:
        try:
            manifest, _ = self.s.latest("E08")
            path = self.s.artifacts / manifest["folder"] / "models.json"
            for m in json.loads(path.read_text(encoding="utf-8")):
                m["quantile"] = math.inf if m["quantile"] is None else m["quantile"]
                model = rul.RulModel.from_dict(m)
                self._rul |= dict.fromkeys(m["test_cells"], model)
            self.rul_run = manifest["run_id"]
        except NotReady:
            pass
        try:
            manifest, metrics = self.s.latest("E07")
            folds = list(dict.fromkeys(b.test_cells for b in self.s.bundles.values()))
            for cells, limit in zip(folds, metrics["history"]["limits_by_fold"], strict=False):
                self._limit |= dict.fromkeys(cells, limit)
            self.history_run = manifest["run_id"]
        except NotReady:
            pass

    # --- history and RUL ------------------------------------------------------------------

    def history(self, cell: str) -> list[dict]:
        """Every reference test: the laboratory capacity, and the estimate if it was accepted."""
        if self.s.problem:
            raise NotReady(self.s.problem)
        if cell not in self._history:
            rows = []
            for (c, rpt), r in sorted(self.s.records.items()):
                if c != cell:
                    continue
                o = assess(self.s.bundles[cell], r.telemetry, self.s.gate)
                ok = o.verdict.decision is not Decision.ABSTAIN
                rows.append({
                    "rpt": rpt, "days": round(r.days, 1), "decision": o.verdict.decision.value,
                    "measured": None if r.quarantine else r.soh,
                    "estimate": o.value if ok else None,
                    "half_width": o.half_width if ok else None,
                })  # fmt: skip
            if not rows:
                raise KeyError(cell)
            self._history[cell] = rows
        return self._history[cell]

    def _earlier(self, cell: str, rpt: int) -> tuple[list[float], list[float]]:
        rows = [h for h in self.history(cell) if h["rpt"] < rpt and h["estimate"] is not None]
        return [h["days"] for h in rows], [h["estimate"] for h in rows]

    def change(self, assessed: dict) -> dict:
        """Compare an accepted estimate with the cell's own earlier estimates."""
        limit = self._limit.get(assessed["cell"])
        estimates = assessed["assessment"]["estimates"]
        if limit is None:
            return {"status": "NOT AVAILABLE", "reason": "Experiment E07 has not been run."}
        if not estimates:
            return {"status": "NOT AVAILABLE", "reason": "The current estimate was withheld."}
        days, values = self._earlier(assessed["cell"], assessed["rpt"])
        d = history_deviation(np.array(days), np.array(values), assessed["days"],
                              estimates[0]["value"])  # fmt: skip
        if math.isnan(d):
            return {"status": "NOT AVAILABLE", "reason": "Fewer than three earlier estimates."}
        return {"status": "OUTSIDE" if d > limit else "WITHIN", "deviation": d, "limit": limit,
                "run_id": self.history_run}  # fmt: skip

    def rul(self, assessed: dict) -> dict:
        cell, estimates = assessed["cell"], assessed["assessment"]["estimates"]
        out = {"status": "WITHHELD", "value_days": None, "half_width_days": None,
               "meaning": RUL_MEANING, "run_id": self.rul_run}  # fmt: skip
        if cell not in self._rul:
            return out | {"reason": "Experiment E08 has not been run."}
        days, values = self._earlier(cell, assessed["rpt"])
        if estimates:
            days, values = [*days, assessed["days"]], [*values, estimates[0]["value"]]
        v = rul.assess(self._rul[cell], np.array(days), np.array(values), bool(estimates))
        if v.reason:
            return out | {"reason": v.reason}
        return out | {"status": "ISSUED", "value_days": v.value, "half_width_days": v.half_width,
                      "reason": ""}  # fmt: skip

    def coherence(self, cell: str) -> dict:
        return coherence.audit(self.history(cell)) | {"battery": cell}

    # --- evidence ---------------------------------------------------------------------------

    def full(self, cell: str, rpt: int, family: str, level: int, seed: int) -> dict:
        """One assessment with everything derived from it."""
        a = self.s.assess_record(cell, rpt, family, level, seed)
        a["change"] = self.change(a)
        a["rul"] = self.rul(a)
        findings = [Finding(f["check"], f["statistic"], f["limit"], f["severity"],
                            f["detected_at_s"]) for f in a["findings"]]  # fmt: skip
        a["coherence"] = self.coherence(cell)
        a["trust"] = trust.reliability(findings, reference_used=self.s.gate.use_current_reference)
        a["rootcause"] = rootcause.explain(a, a["change"])
        a["origin"] = "SIMULATED FAULT" if a["simulated_fault"] else "RECORDED"
        return a

    def passport(self, cell: str, events: list[dict]) -> dict:
        history = self.history(cell)
        accepted = [h for h in history if h["estimate"] is not None]
        r = next(r for r in self.s.records.values() if r.cell_id == cell)
        published, unknown = "PUBLISHED DATASET", "NOT AVAILABLE"
        return {
            "battery": cell,
            "origin": "RECORDED",
            "identity": [
                {"field": "Cell", "value": cell, "source": published},
                {"field": "Test condition", "value": r.condition_id, "source": published},
                {"field": "Chemistry", "value": "NMC / graphite", "source": published},
                {"field": "Format", "value": "502030 polymer pouch, 250 mAh", "source": published},
                {"field": "Rated capacity", "value": f"{isu.RATED_AH * 1000:g} mAh", "source": published},
                {"field": "Manufacturer", "value": "Not recorded", "source": unknown},
                {"field": "Pack configuration", "value": "Single cell", "source": published},
                {"field": "Temperature record", "value": "Not in the dataset", "source": unknown},
            ],
            "configuration": batteries.load().get(self.s.battery).model_dump(),
            "coherence": coherence.audit(history),
            "history": history,
            "latest_accepted": accepted[-1] if accepted else None,
            "data_faults": [{"rpt": h["rpt"], "days": h["days"], "decision": h["decision"]}
                            for h in history if h["decision"] != "NORMAL"],
            "charge_history": "Only reference tests were downloaded, so charge counts are unknown.",
            "events": events,
            "second_life": {
                "status": "NOT ASSESSED",
                "reason": "Needs resistance, self-discharge, insulation and safety tests, which do not exist here.",
            },
        }  # fmt: skip
