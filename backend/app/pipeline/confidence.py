"""Rubric confidence: computed from evidence features, so the model can only nudge it."""
import math

from app.grades import WEAK

BASE_BY_TIER = {1: 0.85, 2: 0.75, 3: 0.65, 4: 0.55, 5: 0.45, 6: 0.35}
FLOOR, CEILING, MAX_ADJUST = 0.3, 0.95, 0.15


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def rubric_confidence(grade, items, killed=False, dep_weak=False, stances=None):
    if grade is None or grade == "untestable":
        return None
    if killed:
        return 0.9
    stances = stances or {}

    def stance(i):
        return stances.get(i["id"], i.get("stance"))

    items = [i for i in items if stance(i) != "irrelevant"]
    sup = [i for i in items if stance(i) == "supports"]
    ref = [i for i in items if stance(i) == "refutes"]
    if grade in WEAK:
        decisive, opposing = ref, sup
    elif grade in ("established", "documented"):
        decisive, opposing = sup, ref
    else:  # contested or speculative: evidence on either side informs the grade
        decisive, opposing = sup + ref, []

    if decisive:
        base = BASE_BY_TIER[min(i["tier"] for i in decisive)]
        if len({i.get("source_id") for i in decisive}) >= 2:
            base += 0.05
        if any(i.get("needs_verification") for i in decisive):
            base -= 0.05
    else:
        tiers = [i["tier"] for i in items]
        base = BASE_BY_TIER[min(tiers)] - 0.15 if tiers else 0.35
    if any(i["tier"] <= 2 for i in opposing):
        base -= 0.10
    if dep_weak and grade in WEAK:
        base += 0.05
    if grade == "plausible_contested":
        base = min(base, 0.7)
    return round(_clamp(base, FLOOR, CEILING), 2)


def apply_adjustment(confidence, adjustment):
    if confidence is None:
        return None
    try:
        adj = float(adjustment or 0)
    except (TypeError, ValueError):
        adj = 0.0
    if not math.isfinite(adj):
        adj = 0.0
    return round(_clamp(confidence + _clamp(adj, -MAX_ADJUST, MAX_ADJUST), FLOOR, CEILING), 2)
