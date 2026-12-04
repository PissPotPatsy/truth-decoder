"""The gold set is the test oracle, so it must be internally consistent."""
import re

from app.grades import GRADES, propagate

KILLABLE = {"textual_provenance", "empirical_world"}


def _by_id(items, key):
    return {i[key]: i for i in items}


def test_ids_unique(gold):
    for key, items in (("source_id", gold["sources"]), ("claim_id", gold["claims"]), ("evidence_id", gold["evidence"])):
        ids = [i[key] for i in items]
        assert len(ids) == len(set(ids)), f"duplicate {key}"


def test_references_resolve(gold):
    sources = _by_id(gold["sources"], "source_id")
    claims = _by_id(gold["claims"], "claim_id")
    for ev in gold["evidence"]:
        assert ev["source_id"] in sources, ev["evidence_id"]
        assert ev["claim_id"] in claims, ev["evidence_id"]
        assert ev["stance"] in {"supports", "refutes", "qualifies", "context"}
        assert 1 <= ev["tier"] <= 6
    evidence_ids = {e["evidence_id"] for e in gold["evidence"]}
    for s in gold["sources"]:
        for ev_id in s.get("provenance_evidence", []):
            assert ev_id in evidence_ids, f"{s['source_id']} -> {ev_id}"


def test_gold_grades_valid_and_cited(gold):
    evidence_ids = {e["evidence_id"] for e in gold["evidence"]}
    for c in gold["claims"]:
        g = c["gold"]
        assert g["grade"] in GRADES, c["claim_id"]
        if c["claim_type"] == "metaphysical":
            assert g["grade"] == "untestable"
            assert g["confidence"] is None
            continue
        assert 0 < g["confidence"] <= 1
        cited = set(re.findall(r"\[(EV-[^\]]+)\]", g["rationale"]))
        assert cited, f"{c['claim_id']} rationale cites nothing"
        assert cited <= evidence_ids, f"{c['claim_id']} cites unknown {cited - evidence_ids}"


def test_every_gradeable_claim_has_evidence(gold):
    has_ev = {e["claim_id"] for e in gold["evidence"]}
    for c in gold["claims"]:
        if c["claim_type"] != "metaphysical":
            assert c["claim_id"] in has_ev, c["claim_id"]


def test_gold_grades_survive_propagation(gold):
    grades = {c["claim_id"]: c["gold"]["grade"] for c in gold["claims"]}
    for c in gold["claims"]:
        deps = [e["dst"] for e in gold["edges"] if e["src"] == c["claim_id"] and e["rel"] == "DEPENDS_ON"]
        assert propagate(c["gold"]["grade"], [grades[d] for d in deps]) == c["gold"]["grade"], c["claim_id"]


def test_kill_switch_claims_are_graded_fabricated(gold):
    sources = _by_id(gold["sources"], "source_id")
    for c in gold["claims"]:
        derived = [e["dst"] for e in gold["edges"] if e["src"] == c["claim_id"] and e["rel"] == "DERIVED_FROM"]
        fabricated = any(sources[d].get("provenance_status") == "fabricated" for d in derived if d in sources)
        if fabricated and c["claim_type"] in KILLABLE:
            assert c["gold"]["grade"] == "fabricated_provenance", c["claim_id"]


def test_dois_well_formed(gold):
    for s in gold["sources"]:
        if s.get("doi"):
            assert re.fullmatch(r"10\.\d{4,9}/\S+", s["doi"]), s["source_id"]


def test_seeded_sources_keep_retraction_flags(session):
    from app.models import Source

    # Regression: the seeder dropped is_retracted, so the retracted Biondi paper loaded as sound.
    assert session.get(Source, "S-biondi-2022").is_retracted is True
    assert session.get(Source, "S-holliday-2023").is_retracted in (False, None)
