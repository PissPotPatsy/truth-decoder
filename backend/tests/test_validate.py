from app.pipeline.validate import check_quotes, validate_argument, validate_judge

ALLOWED = {"EV-a", "EV-b", "CH-EV-c"}


def test_uncited_sentence_rejected():
    errs = validate_argument([{"sentence": "It is true.", "cites": []}], ALLOWED)
    assert errs and "no citation" in errs[0]


def test_unknown_id_rejected():
    errs = validate_argument([{"sentence": "It is true.", "cites": ["EV-zzz"]}], ALLOWED)
    assert errs and "EV-zzz" in errs[0]


def test_valid_argument_passes():
    assert validate_argument([{"sentence": "Shown here.", "cites": ["EV-a", "CH-EV-c"]}], ALLOWED) == []


def test_judge_metaphysical_must_be_untestable():
    out = {"grade": "contradicted", "rationale": [{"sentence": "x", "cites": ["EV-a"]}], "confidence_adjustment": 0}
    errs = validate_judge(out, ALLOWED, "metaphysical")
    assert any("untestable" in e for e in errs)


def test_judge_rejects_unknown_grade():
    out = {"grade": "probably", "rationale": [{"sentence": "x", "cites": ["EV-a"]}], "confidence_adjustment": 0}
    assert validate_judge(out, ALLOWED, "empirical_world")


def test_quote_must_match_corpus():
    corpus = ["The review found remote-viewing reports had never been used to guide intelligence operations."]
    ok = [{"sentence": 'It says reports "had never been used to guide intelligence operations".', "cites": ["EV-a"]}]
    bad = [{"sentence": 'It says reports "were decisive in three hostage rescues".', "cites": ["EV-a"]}]
    assert check_quotes(ok, corpus) == []
    assert check_quotes(bad, corpus)
