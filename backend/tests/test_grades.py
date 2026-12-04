from app.grades import propagate


def test_strong_claim_capped_by_weak_dependency():
    assert propagate("established", ["contradicted"]) == "unsupported"
    assert propagate("plausible_contested", ["fabricated_provenance"]) == "unsupported"


def test_weaker_own_grade_kept():
    assert propagate("contradicted", ["contradicted"]) == "contradicted"
    assert propagate("unsupported", ["contradicted"]) == "unsupported"


def test_strong_dependencies_do_not_lift():
    assert propagate("speculative", ["documented", "established"]) == "speculative"


def test_untestable_is_untouched_and_ignored():
    assert propagate("untestable", ["contradicted"]) == "untestable"
    assert propagate("established", ["untestable"]) == "established"


def test_speculative_dependency_caps_at_speculative():
    assert propagate("established", ["speculative"]) == "speculative"
