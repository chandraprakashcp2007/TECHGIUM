"""Evidence for why a result was flagged. Telemetry alone never confirms a physical fault."""

from __future__ import annotations

# check: (other explanations, what to inspect)
GUIDE = {
    "missing": ("Loose connector, logger overload or a radio gap", "Check the connector and logger, then record again"),
    "gap": ("Logger restart, pause in the test or a lost connection", "Compare the logger's own record with the test schedule"),
    "interval": ("A different logger setting or export", "Confirm the sampling interval of the recorder"),
    "timestamps": ("Clock reset, export rounding or merged files", "Check the logger clock and the export step"),
    "stuck": ("Frozen converter, repeated value after a lost reading, or coarse resolution", "Compare with a multimeter while the load changes"),
    "jump_v": ("Loose sense wire, load change or a sensor step", "Inspect the voltage sense wiring; check for a real load change"),
    "noise_v": ("Electrical interference, poor ground or a noisy load", "Check grounding and shielding"),
    "jump_i": ("Real load change, range switching or a sensor step", "Compare with the commanded current"),
    "noise_i": ("Electrical interference or a noisy load", "Check the shunt connection and grounding"),
    "shape": ("Unusual ageing, a different temperature or rate, or a wrong voltage or current reading", "Repeat the test under standard conditions with a second meter"),
    "level_i": ("Wrong current scale or offset, or a different test programme", "Calibrate the current sensor against a reference meter"),
    "drift_i": ("Sensor warming up, or a programme that changes the current", "Compare the sensor with a reference at the start and end"),
}  # fmt: skip


def explain(assessed: dict, history: dict) -> dict:
    """Collect evidence from an assessment payload. Only accepted numbers are present in it."""
    a, findings = assessed["assessment"], assessed["findings"]
    decision = assessed["decision"]
    observations = [
        {"what": f["label"], "value": f"{f['statistic']:.4g} {f['unit']}",
         "limit": f"{f['limit']:.4g} {f['unit']}", "at_s": f["detected_at_s"],
         "severity": f["severity"], "meaning": f["explains"]}
        for f in findings
    ]  # fmt: skip
    alternatives = [{"check": f["label"], "text": GUIDE[f["check"]][0]} for f in findings]
    inspect = [GUIDE[f["check"]][1] for f in findings]
    if history["status"] == "OUTSIDE":
        observations.append({
            "what": "Change from this cell's own history", "value": f"{history['deviation']:.1%}",
            "limit": f"{history['limit']:.1%}", "at_s": None, "severity": "WARNING",
            "meaning": "The estimate is far from the line through the last three estimates."})  # fmt: skip
        alternatives.append(
            {
                "check": "Change from history",
                "text": "Real rapid ageing, a new current-sensor error, or different test conditions",
            }
        )
        inspect.append(
            "Repeat the reference test and compare the current sensor with a second meter"
        )
    if assessed["simulated_fault"]:
        summary = (
            "A simulated fault was added on purpose, so its cause is known: "
            + assessed["simulated_fault"]["name"]
            + "."
        )
    elif observations:
        summary = "The recording is unusual. The data does not show which cause is right."
    elif decision == "ABSTAIN":
        summary = (
            "No sensor check fired. The estimate was withheld for another reason, shown below."
        )
    else:
        summary = "Nothing unusual was found, so there is no event to explain."
    return {
        "summary": summary,
        "confirmed": False,
        "observations": observations,
        "gate_reasons": a["reasons"],
        "alternatives": alternatives,
        "inspect": list(dict.fromkeys(inspect)),
        "history": history,
        "caution": "This is evidence, not a diagnosis. No physical fault has been confirmed.",
    }
