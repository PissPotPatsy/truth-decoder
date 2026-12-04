"""Evidence is ranked by what it is, never by who produced it or where it appeared."""
from app.grades import EVIDENCE_TYPES, TYPE_TIER, type_for_tier


def test_six_types_map_to_six_tiers():
    assert [TYPE_TIER[t] for t in EVIDENCE_TYPES] == [1, 2, 3, 4, 5, 6]
    assert all(type_for_tier(TYPE_TIER[t]) == t for t in EVIDENCE_TYPES)


def test_every_gold_evidence_item_has_a_type_and_matching_tier(gold):
    src = {s["source_id"]: s for s in gold["sources"]}
    for e in gold["evidence"]:
        assert e["evidence_type"] in EVIDENCE_TYPES, e["evidence_id"]
        expected = 6 if src[e["source_id"]].get("is_retracted") else TYPE_TIER[e["evidence_type"]]
        assert e["tier"] == expected, e["evidence_id"]


def test_prompts_hold_both_accounts_to_one_standard():
    from app.pipeline.prompts import JUDGE_SYSTEM
    assert "same standard" in JUDGE_SYSTEM and "consensus" in JUDGE_SYSTEM
