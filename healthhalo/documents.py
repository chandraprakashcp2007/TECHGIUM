"""Printable reports other than the main evidence report. Every value names its kind."""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape

CSS = """@page { size: A4; margin: 14mm; } * { box-sizing: border-box; }
body { font: 14px/1.5 "Segoe UI", "Nirmala UI", system-ui, sans-serif; color: #111820; background: #fff;
  max-width: 820px; margin: 0 auto; padding: 32px 24px; }
header { display: flex; justify-content: space-between; align-items: baseline; gap: 16px;
  border-bottom: 2px solid #111820; padding-bottom: 12px; }
h1 { font: 600 26px/1.2 Georgia, serif; margin: 0; } h2 { font: 600 16px/1.3 Georgia, serif; margin: 24px 0 8px; }
.brand { font-weight: 600; color: #176b66; } .banner { border: 1px solid #94651b; background: #f5eedc; padding: 8px 12px; }
.big { font: 600 26px/1.2 Georgia, serif; margin: 16px 0 4px; }
table { width: 100%; border-collapse: collapse; } th, td { text-align: left; vertical-align: top;
  padding: 6px 12px 6px 0; border-bottom: 1px solid #e2e7e8; } th { font-weight: 600; }
ul { margin: 0; padding-left: 20px; } footer { margin-top: 24px; border-top: 1px solid #e2e7e8;
  padding-top: 12px; color: #56636f; font-size: 12.5px; }
@media print { body { padding: 0; font-size: 13px; } tr { break-inside: avoid; } }"""


def _table(head: list[str], rows: list[list]) -> str:
    if not rows:
        return "<p>None.</p>"
    top = "".join(f"<th>{escape(h)}</th>" for h in head)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in r) + "</tr>" for r in rows
    )
    return f"<table><tr>{top}</tr>{body}</table>"


def _list(items) -> str:
    items = list(items)
    return (
        "<ul>" + "".join(f"<li>{escape(str(i))}</li>" for i in items) + "</ul>"
        if items
        else "<p>None.</p>"
    )


def _page(title: str, sections: list[tuple[str, str]], banner: str = "") -> str:
    parts = "".join(f"<h2>{escape(h)}</h2>{body}" if h else body for h, body in sections)
    note = f'<p class="banner">{escape(banner)}</p>' if banner else ""
    made = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
        f"<style>{CSS}</style></head><body><header><h1>{escape(title)}</h1>"
        f'<span class="brand">HEALTHHALO</span></header>{note}{parts}<footer>Made {made}. Research '
        "prototype report, not an official or accredited document.</footer></body></html>\n"
    )


def _fault(a: dict) -> str:
    f = a["simulated_fault"]
    return (
        f"Simulated fault: {f['name']}, {f['size']:g} {f['unit']}, was added to this recording."
        if f
        else ""
    )


def _record(a: dict) -> str:
    p = a["assessment"]["provenance"]
    return _table(["Item", "Value"], [
        ["Cell and test", f"{a['cell']}, reference test {a['rpt']}, day {a['days']:g}"],
        ["Data origin", a["origin"]], ["Dataset", p["dataset_id"]], ["Decision", a["decision"]],
        ["Model run", p["run_id"]]])  # fmt: skip


def sensor(a: dict) -> str:
    t = a["trust"]
    return _page("Sensor Reliability Report", [
        ("", f'<p class="big">{escape(t["overall"].capitalize())}</p>'),
        ("Recording", _record(a)),
        ("Reliability by dimension", _table(["Dimension", "Result", "Meaning"],
                                            [[d["name"], d["status"], d["detail"]] for d in t["dimensions"]])),
        ("Checks that fired", _table(["Check", "Severity", "Measured", "Limit"], [
            [f["label"], f["severity"], f"{f['statistic']:.4g} {f['unit']}", f"{f['limit']:.4g} {f['unit']}"]
            for f in a["findings"]])),
        ("What these checks cannot see", _list(t["blind_spots"])),
    ], _fault(a))  # fmt: skip


def root_cause(a: dict) -> str:
    r = a["rootcause"]
    return _page("RootCause Report", [
        ("", f"<p>{escape(r['summary'])}</p>"),
        ("Recording", _record(a)),
        ("Observations", _table(["Observation", "Value", "Limit", "Meaning"], [
            [o["what"], o["value"], o["limit"], o["meaning"]] for o in r["observations"]])),
        ("Reasons from the gate", _list(r["gate_reasons"])),
        ("Other possible explanations", _list(f"{x['check']}: {x['text']}" for x in r["alternatives"])),
        ("Suggested inspection", _list(r["inspect"])),
        ("Caution", f"<p>{escape(r['caution'])}</p>"),
    ], _fault(a))  # fmt: skip


def rul(a: dict, metrics: dict | None) -> str:
    r = a["rul"]
    if r["status"] == "ISSUED":
        head = f"{r['value_days']:.0f} days, plus or minus {r['half_width_days']:.0f}"
    else:
        head = "Prediction withheld — insufficient reliable evidence"
    rows = []
    if metrics:
        names = {
            "ridge": "Ridge (in use)",
            "mean_life": "Average lifetime",
            "trend": "Straight-line trend",
        }
        rows = [[names[k], f"{m['mae_days']['value']:.0f}", f"{m['median_half_width_days']:.0f}"]
                for k, m in metrics["methods"].items()]  # fmt: skip
    return _page("Remaining Useful Life Report", [
        ("", f'<p class="big">{escape(head)}</p><p>{escape(r["reason"])}</p>'),
        ("What RUL means here", f"<p>{escape(r['meaning'])} It is not a vehicle lifetime.</p>"),
        ("Recording", _record(a)),
        ("How well RUL methods did on held-out cells", _table(["Method", "Mean error, days", "Median interval half-width, days"], rows)),
    ], _fault(a))  # fmt: skip


def passport(p: dict) -> str:
    def share(x):
        return "Withheld" if x is None else f"{x:.1%}"

    return _page("Battery LifeCycle Passport", [
        ("Identity", _table(["Field", "Value", "Source"], [[i["field"], i["value"], i["source"]] for i in p["identity"]])),
        ("Health history", _table(["Test", "Day", "Laboratory capacity (measured)", "Estimate (predicted)", "Decision"], [
            [h["rpt"], h["days"], "Not usable" if h["measured"] is None else share(h["measured"]),
             share(h["estimate"]), h["decision"]] for h in p["history"]])),
        ("Remaining life history", "<p>None. No RUL estimate has passed the reliability gate.</p>"),
        ("Charge and discharge history", f"<p>{escape(p['charge_history'])}</p>"),
        ("Repairs, recalibration and other events (USER ENTERED, not verified)",
         _table(["Date", "Kind", "Detail"], [[e["happened_on"], e["kind"], e["detail"]] for e in p["events"]])),
        ("Second life", f"<p><b>{escape(p['second_life']['status'])}.</b> {escape(p['second_life']['reason'])}</p>"),
    ], "A research record of a published laboratory cell. It is not an EU battery passport.")  # fmt: skip


def alert_history(alerts: list[dict]) -> str:
    def when(t):
        return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d %H:%M:%S")

    rows = [[a["id"], when(a["created_at"]), a["severity"], a["origin"], a["battery"], a["text"]["en"], a["count"],
             ", ".join(f"{d['channel']}: {d['status']} ({d['mode']})" for d in a["deliveries"])] for a in alerts]  # fmt: skip
    return _page("Alert History", [("Alerts (UTC)", _table(
        ["ID", "Time", "Severity", "Origin", "Battery", "Message", "Seen", "Delivery"], rows))])  # fmt: skip


def experiments(runs: dict[str, tuple[dict, dict]]) -> str:
    out = []
    if "E07" in runs:
        manifest, m = runs["E07"]
        out.append(("Health models on clean, held-out cells", _table(
            ["Model", "Mean error", "Difference from linear", "Coverage", "Median half-width"],
            [[k, f"{v['mae']['value']:.4f}",
              f"{v['mae_minus_linear']['value']:+.4f} [{v['mae_minus_linear']['ci95'][0]:+.4f}, {v['mae_minus_linear']['ci95'][1]:+.4f}]",
              f"{v['coverage']['value']:.1%}", f"{v['median_half_width']:.3f}"] for k, v in m["models"].items()])
            + f"<p>Run {escape(manifest['run_id'])}</p>"))  # fmt: skip
        s = m["risk_gate"]["matched_on_corrupted"]["corrupted"]
        out.append(("Gates on simulated faults, at the same answer rate", _table(
            ["Gate", "Answered as normal", "Silent error above 0.10"],
            [[k, f"{s['normal'][k]['value']:.1%}", f"{s['silent_large'][k]['value']:.1%}"] for k in ("width", "both", "risk")])))  # fmt: skip
    if "E08" in runs:
        manifest, m = runs["E08"]
        out.append(("Remaining useful life", _table(["Method", "Mean error, days", "Median half-width, days"],
            [[k, f"{v['mae_days']['value']:.0f}", f"{v['median_half_width_days']:.0f}"] for k, v in m["methods"].items()])
            + f"<p>Share answered by the gate: {m['answered_by_gate']:.0%}. Run {escape(manifest['run_id'])}</p>"))  # fmt: skip
    if "E09" in runs:
        manifest, m = runs["E09"]
        out.append(("Two external cells, frozen models", _table(["Cell", "Mean error", "Coverage", "Abstained"],
            [[k, f"{v['mae']:.3f}", f"{v['coverage']:.1%}", f"{v['decisions'].get('ABSTAIN', 0):.1%}"] for k, v in m["cells"].items()])
            + f"<p>Two cells are a case study, not a validation. Run {escape(manifest['run_id'])}</p>"))  # fmt: skip
    return _page("Experiment Comparison Report", out or [("", "<p>No experiment has been run.</p>")],
                 "Small laboratory dataset. Sensor faults are simulated.")  # fmt: skip
