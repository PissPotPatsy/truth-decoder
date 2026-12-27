"""The claims about the Smithsonian: nine claims and four rivals, both sides graded by the same rules."""
import json
import re
from pathlib import Path

import pytest

from app.pipeline.confidence import MAX_ADJUST, rubric_confidence

GOLD = json.loads((Path(__file__).parents[1] / "seed" / "gold_set.json").read_text(encoding="utf-8"))
CLM = {c["claim_id"]: c for c in GOLD["claims"]}
EV = {e["evidence_id"]: e for e in GOLD["evidence"]}
SRC = {s["source_id"]: s for s in GOLD["sources"]}

GRADES = {
    "CLM-SI-RECORDS": ("documented", 0.75), "CLM-ORTH-SI-RECORDS": ("plausible_contested", 0.6),
    "CLM-SI-FEDERAL": ("documented", 0.85), "CLM-SI-INVENTORY": ("established", 0.75), "CLM-SI-LANGLEY": ("documented", 0.75),
    "CLM-SI-EARLYMAN": ("plausible_contested", 0.7), "CLM-ORTH-SI-EARLYMAN": ("plausible_contested", 0.55),
    "CLM-SI-REMAINS": ("documented", 0.85), "CLM-SI-HIDES": ("unsupported", 0.6), "CLM-ORTH-SI-HIDES": ("speculative", 0.6),
    "CLM-SI-GIANTS": ("plausible_contested", 0.55), "CLM-ORTH-SI-GIANTS": ("plausible_contested", 0.55),
    "CLM-SI-HRDLICKA": ("documented", 0.75),
}


def _items(claim_id):
    return [e for e in GOLD["evidence"] if e["claim_id"] == claim_id]


@pytest.mark.parametrize("claim_id", GRADES)
def test_the_grade_is_filed_within_the_rubric(claim_id):
    g = CLM[claim_id]["gold"]
    assert (g["grade"], g["confidence"]) == GRADES[claim_id]
    assert CLM[claim_id]["cluster"] == "Museums & hidden evidence"
    rubric = rubric_confidence(g["grade"], [{"id": e["evidence_id"], "stance": e["stance"], "tier": e["tier"], "source_id": e["source_id"],
                                             "needs_verification": SRC[e["source_id"]].get("needs_verification")} for e in _items(claim_id)])
    assert abs(g["confidence"] - rubric) <= MAX_ADJUST + 1e-9, (g["confidence"], rubric)


def test_each_alternative_and_its_rival_are_joined():
    pairs = {(e["src"], e["dst"]) for e in GOLD["edges"] if e["rel"] == "RIVAL_OF"}
    for name in ("RECORDS", "EARLYMAN", "HIDES", "GIANTS"):
        assert (f"CLM-SI-{name}", f"CLM-ORTH-SI-{name}") in pairs


def test_the_1951_destruction_is_filed_on_the_three_claims_it_bears_on():
    want = {"CLM-SI-HIDES": "supports", "CLM-ORTH-SI-HIDES": "refutes", "CLM-SI-INVENTORY": "qualifies"}
    got = {e["claim_id"]: e for e in GOLD["evidence"] if e["source_id"] == "S-si-a90748"}
    assert {k: e["stance"] for k, e in got.items()} == want
    for claim_id, e in got.items():
        assert e["evidence_type"] == "primary_text" and "29 June 1951" in e["summary"] and "reason" in e["summary"]
        assert f"[{e['evidence_id']}]" in CLM[claim_id]["gold"]["rationale"]
    assert "motive" in got["CLM-SI-HIDES"]["summary"] and "different body" in got["CLM-SI-HIDES"]["summary"]


def test_hiding_finds_is_left_open_and_says_what_would_settle_it():
    r = CLM["CLM-SI-HIDES"]["gold"]["rationale"]
    assert "isn't ruled out" in r and "would settle it" in r


def test_the_study_of_grave_length_is_on_both_seven_foot_claims():
    got = {e["claim_id"]: e["stance"] for e in GOLD["evidence"] if e["source_id"] == "S-si-petersen-2011"}
    assert got == {"CLM-SI-GIANTS": "qualifies", "CLM-ORTH-SI-GIANTS": "refutes"}


def test_the_bias_claim_states_its_limits():
    limits = EV["EV-si-hrd-limits"]["summary"]
    assert "doesn't accuse" in limits and "damaged joint" in limits and "published" in limits
    assert "[EV-si-hrd-limits]" in CLM["CLM-SI-HRDLICKA"]["gold"]["rationale"]
    assert "own claim" in CLM["CLM-SI-HRDLICKA"]["gold"]["rationale"]


def test_the_checkers_corrections_are_in():
    assert "twelve months" in EV["EV-si-lang-contract"]["summary"]
    assert "[EV-si-lang-disclosed]" in CLM["CLM-SI-LANGLEY"]["gold"]["rationale"]
    assert "eight" in EV["EV-si-hide-printed"]["summary"]
    assert "typo" in EV["EV-si-giant-adena"]["summary"]  # the Cresap figure is disputed
    text = json.dumps([[c for c in GOLD["claims"] if "-SI-" in c["claim_id"]], [e for e in GOLD["evidence"] if e["evidence_id"].startswith("EV-si-")]], ensure_ascii=False)
    assert not re.search(r"\bHrdlicka\b", text)  # his name is written one way
