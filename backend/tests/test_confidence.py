from app.pipeline.confidence import apply_adjustment, rubric_confidence


def _item(stance, tier, sid="S1"):
    return {"id": f"EV-{stance}-{tier}-{sid}", "stance": stance, "tier": tier, "source_id": sid, "kind": "evidence"}


def test_stronger_tier_gives_higher_confidence():
    strong = rubric_confidence("contradicted", [_item("refutes", 1)])
    weak = rubric_confidence("contradicted", [_item("refutes", 5)])
    assert strong > weak


def test_strong_opposing_evidence_lowers_confidence():
    alone = rubric_confidence("contradicted", [_item("refutes", 2)])
    opposed = rubric_confidence("contradicted", [_item("refutes", 2), _item("supports", 2, "S2")])
    assert opposed < alone


def test_kill_switch_is_high_confidence():
    assert rubric_confidence("fabricated_provenance", [], killed=True) >= 0.85


def test_untestable_has_no_confidence():
    assert rubric_confidence("untestable", []) is None


def test_adjustment_is_clamped():
    assert apply_adjustment(0.7, 0.9) == 0.85
    assert apply_adjustment(0.7, -0.9) == 0.55
    assert apply_adjustment(0.94, 0.15) == 0.95
