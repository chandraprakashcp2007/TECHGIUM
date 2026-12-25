"""Battery Health Evidence Report: one self-contained, printable HTML file."""

from __future__ import annotations

import hashlib
import json
from html import escape

from healthhalo import batteryc


def digest(data: dict) -> str:
    """Fingerprint of the reported evidence. Detects edits; it is not a signature."""
    keys = ("assessment", "decision", "grade", "findings", "cell", "rpt", "simulated_fault")
    body = json.dumps({k: data[k] for k in keys}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def _rows(pairs: list[tuple[str, str]]) -> str:
    return "".join(f"<tr><th>{escape(a)}</th><td>{escape(b)}</td></tr>" for a, b in pairs)


def render(data: dict) -> str:
    a = data["assessment"]
    p, fault, mark = a["provenance"], data["simulated_fault"], digest(data)
    if a["estimates"]:
        e = a["estimates"][0]
        headline = (
            f'<p class="big">{e["value"]:.1%}</p><p>State of health, as a share of rated capacity.'
            f"<br>{e['nominal_coverage']:.0%} prediction interval: "
            f"<b>{e['lower']:.1%} to {e['upper']:.1%}</b></p>"
            f'<p class="note">{escape(e["interval_semantics"])}</p>'
        )
    else:
        headline = (
            '<p class="big none">No reliable estimate is available</p>'
            "<p>The system declined to report a state of health for this recording.</p>"
        )
    reasons = "".join(f"<li>{escape(r)}</li>" for r in a["reasons"]) or "<li>None.</li>"
    findings = "".join(
        f"<tr><td>{escape(f['label'])}</td><td>{escape(f['severity'].title())}</td>"
        f"<td>{f['statistic']:.4g} {escape(f['unit'])}</td>"
        f"<td>{f['limit']:.4g} {escape(f['unit'])}</td><td>{f['detected_at_s']:.0f} s</td></tr>"
        for f in data["findings"]
    )
    table = (
        "<table class='grid'><tr><th>Check</th><th>Severity</th><th>Measured</th>"
        f"<th>Warning limit</th><th>Detected at</th></tr>{findings}</table>"
        if findings
        else f"<p>No check exceeded its limit. Checks run: "
        f"{escape(', '.join(data['checks_run']))}.</p>"
    )
    banner = ""
    if fault:
        sourced = "a documented sensor limit" if fault["sourced"] else "an illustrative level"
        gap = "" if fault["unit"].startswith("%") else " "
        banner = (
            f'<p class="banner"><b>Simulated fault.</b> {escape(fault["name"])}, '
            f"{fault['size']:g}{gap}{escape(fault['unit'])} ({sourced}), was added to this "
            f"recording for an experiment. Battery-C {batteryc.VERSION}, seed {fault['seed']}.</p>"
        )
    facts = _rows([
        ("Source", "ISU-ILCC Battery Aging Dataset, doi 10.25380/iastate.22582234.v2, CC BY 4.0"),
        ("Cell", f"{data['cell']}, reference test {data['rpt']} (day {data['days']:g})"),
        ("Assessed", p["issued_at"][:19].replace("T", " ") + " UTC"),
        ("Decision", f"{data['decision']} (status {a['status']})"),
        ("Evidence grade", f"{data['grade']}. {data['grade_meaning']}"),
        ("Method", f"{p['method']}, version {p['method_version']}"),
        ("Model run", p["run_id"]),
        ("Validation", "Held-out cell; internal validation on one dataset only"),
    ])  # fmt: skip
    limits = "".join(f"<li>{escape(x)}</li>" for x in data["limitations"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Battery Health Evidence Report {escape(data["cell"])}</title>
<style>
@page {{ size: A4; margin: 14mm; }}
* {{ box-sizing: border-box; }}
body {{ font: 14px/1.5 "Segoe UI", system-ui, sans-serif; color: #111820; background: #fff;
  max-width: 780px; margin: 0 auto; padding: 32px 24px; }}
header {{ display: flex; justify-content: space-between; align-items: baseline; gap: 16px;
  border-bottom: 2px solid #111820; padding-bottom: 12px; }}
h1 {{ font: 600 26px/1.2 Georgia, serif; margin: 0; }}
h2 {{ font: 600 16px/1.3 Georgia, serif; margin: 24px 0 8px; }}
.brand {{ font-weight: 600; color: #176b66; }}
.big {{ font: 600 44px/1.1 Georgia, serif; margin: 20px 0 8px; }}
.big.none {{ font-size: 30px; }}
.note, footer {{ color: #56636f; font-size: 12.5px; }}
.banner {{ border: 1px solid #94651b; background: #f5eedc; padding: 8px 12px; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; vertical-align: top; padding: 6px 12px 6px 0;
  border-bottom: 1px solid #e2e7e8; }}
th {{ font-weight: 600; }} table:not(.grid) th {{ width: 130px; }}
ul {{ margin: 0; padding-left: 20px; }}
footer {{ margin-top: 24px; border-top: 1px solid #e2e7e8; padding-top: 12px;
  overflow-wrap: anywhere; }}
h2, table, .banner {{ break-inside: avoid; }}
@media print {{ body {{ padding: 0; font-size: 13px; }} h2 {{ margin-top: 16px; }} }}
</style></head><body>
<header><h1>Battery Health Evidence Report</h1><span class="brand">HEALTHHALO</span></header>
{banner}{headline}
<h2>Reasons and warnings</h2><ul>{reasons}</ul>
<h2>Evidence</h2><table>{facts}</table>
<h2>Sensor quality</h2>{table}
<h2>Limitations</h2><ul>{limits}</ul>
<footer>This is a research prototype report, not an official or accredited battery certificate.
<br>Evidence fingerprint (SHA-256, not a signature): {mark}</footer>
</body></html>
"""
