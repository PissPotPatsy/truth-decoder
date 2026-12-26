"""Combine independent judgements from a panel of judges in different model families.

Panels of judges from disjoint model families agree with human ratings better than a single large judge
and show less self-preference bias (Verga et al. 2024, "Replacing Judges with Juries"). The final grade is
the lower median of the votes, so a split panel errs on the cautious side, and disagreement is reported.
If most jurors say the claim can't be tested, that is the answer.
"""
from collections import Counter

from app.grades import SUPPORT_RANK


def aggregate(votes: list[tuple[str, dict]]) -> dict:
    """votes: [(juror_name, judge_output)] with valid grades. Returns the combined decision."""
    graded = [(name, out) for name, out in votes if out.get("grade") in SUPPORT_RANK]
    if 2 * len(graded) < len(votes):  # most said untestable
        name, out = next((n, o) for n, o in votes if o.get("grade") not in SUPPORT_RANK)
        return {"grade": out["grade"], "agreement": 1 - len(graded) / len(votes), "chosen": name, "out": out}
    ranks = sorted(SUPPORT_RANK[o["grade"]] for _, o in graded)
    target = ranks[(len(ranks) - 1) // 2]
    at_target = [(n, o) for n, o in graded if SUPPORT_RANK[o["grade"]] == target]
    grade = Counter(o["grade"] for _, o in at_target).most_common(1)[0][0]
    chosen_name, chosen = next((n, o) for n, o in at_target if o["grade"] == grade)
    agreement = len(at_target) / len(votes)  # documented and established are the same rank, so they agree
    return {"grade": grade, "agreement": agreement, "chosen": chosen_name, "out": chosen}
