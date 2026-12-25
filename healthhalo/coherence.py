"""Prediction Coherence Audit: do a battery's accepted estimates agree with each other?

A consistent history is not proof of a correct one. An inconsistent one means that at least one
estimate is wrong, although not which.
"""

from __future__ import annotations

RULES = {
    "rise": "Health rises further than both intervals allow. Capacity does not normally recover.",
    "drop": "Health falls further than both intervals allow between two neighbouring tests.",
    "order": "The test dates repeat or run backwards.",
}


def check(earlier: list[tuple[float, float, float]], new: tuple[float, float, float]) -> list[str]:
    """Rules broken by a new (day, value, half-width) given the earlier accepted ones, in order."""
    day, value, half = new
    out = []
    if earlier and day <= earlier[-1][0]:
        out.append("order")
    # Compared with every earlier estimate: a slow series of small rises is still a rise.
    if any(value - half > v + h for _, v, h in earlier):
        out.append("rise")
    if earlier and value + half < earlier[-1][1] - earlier[-1][2]:
        out.append("drop")
    return out


def audit(history: list[dict]) -> dict:
    """Audit rows with rpt, days, estimate and half_width. Withheld rows are counted, not judged."""
    seen: list[tuple[float, float, float]] = []
    problems = []
    for h in history:
        if h["estimate"] is None:
            continue
        new = (h["days"], h["estimate"], h["half_width"])
        for rule in check(seen, new):
            problems.append({"rpt": h["rpt"], "days": h["days"], "rule": rule,
                             "meaning": RULES[rule]})  # fmt: skip
        seen.append(new)
    steps = [abs(b[1] - a[1]) for a, b in zip(seen, seen[1:], strict=False)]
    if len(seen) < 2:
        status = "NOT AVAILABLE"
    else:
        status = "INCONSISTENT" if problems else "CONSISTENT"
    return {
        "status": status,
        "judged": len(seen),
        "withheld": len(history) - len(seen),
        "problems": problems,
        "largest_step": max(steps, default=None),
        "median_half_width": sorted(h for _, _, h in seen)[len(seen) // 2] if seen else None,
        "caution": "Only jumps larger than the intervals can be seen. Consistent does not mean correct.",
    }
