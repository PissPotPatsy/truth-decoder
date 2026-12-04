from app.grades import SUPPORT_RANK
from app.llm import FakeLLM
from app.models import Chunk, Claim, Verdict
from app.pipeline.adjudicate import adjudicate
from app.pipeline.extract import extract_claims
from app.pipeline.retrieve import retrieve
from app.pipeline.trace import trace_claim


class CountingLLM(FakeLLM):
    def __init__(self):
        super().__init__()
        self.calls = []

    def json(self, role, system, user):
        self.calls.append(role)
        return super().json(role, system, user)


class ScriptedJudgeLLM(FakeLLM):
    """Returns an invalid judge output `bad_times` times, then defers to FakeLLM."""

    def __init__(self, bad_times):
        super().__init__()
        self.bad_times = bad_times

    def json(self, role, system, user):
        if role == "judge" and self.bad_times > 0:
            self.bad_times -= 1
            return {"grade": "contradicted", "rationale": [{"sentence": "Trust me.", "cites": []}], "confidence_adjustment": 0}
        return super().json(role, system, user)


def test_kill_switch_skips_models(session, embedder, settings):
    llm = CountingLLM()
    v = adjudicate(session, "CLM-THOTH-002", llm, embedder, settings)
    assert v["grade"] == "fabricated_provenance"
    assert llm.calls == []
    assert set(v["cited_evidence"]) == {"EV-thoth-doreal", "EV-thoth-barkun"}


def test_metaphysical_is_untestable_without_models(session, embedder, settings):
    llm = CountingLLM()
    v = adjudicate(session, "CLM-ENOCH-SRC", llm, embedder, settings)
    assert v["grade"] == "untestable" and v["confidence"] is None and llm.calls == []


def test_dependency_caps_dependent_claim(session, embedder, llm, settings):
    # If the premise is later found contradicted, a claim built on it can be at most unsupported.
    session.add(Verdict(claim_id="CLM-YDIH-001", version=9, status="graded", grade="contradicted", confidence=0.8, judged_by="test"))
    session.commit()
    v = adjudicate(session, "CLM-GT43-001", llm, embedder, settings)
    assert SUPPORT_RANK[v["grade"]] <= SUPPORT_RANK["unsupported"]


def test_trace_reports_dependencies(session):
    t = trace_claim(session, "CLM-GT43-001")
    assert t.dependencies == [{"claim_id": "CLM-YDIH-001", "grade": "plausible_contested"}]
    assert not t.dep_weak and not t.killed


def test_retrieval_is_balanced_and_excludes_own_chunks(session, embedder):
    claim = session.get(Claim, "CLM-YDIH-001")
    items = retrieve(session, claim, embedder, k_per_layer=2)
    direct = {i["id"] for i in items if i["kind"] == "evidence"}
    chunks = [i for i in items if i["kind"] == "chunk"]
    assert direct >= {"EV-ydih-holliday", "EV-ydih-firestone"}
    assert all(c["origin_claim_id"] != "CLM-YDIH-001" for c in chunks)
    for layer in ("advocate", "counter", "primary", "neutral"):
        assert sum(1 for c in chunks if c["layer"] == layer) <= 2


def test_strong_evidence_on_both_sides_flags_review(session, embedder, llm, settings):
    v = adjudicate(session, "CLM-STARE-001", llm, embedder, settings)  # measurements on both sides
    assert v["needs_review"] is True


def test_verdicts_are_versioned(session, embedder, llm, settings):
    adjudicate(session, "CLM-RICHAT-001", llm, embedder, settings)
    adjudicate(session, "CLM-RICHAT-001", llm, embedder, settings)
    rows = session.query(Verdict).filter_by(claim_id="CLM-RICHAT-001").order_by(Verdict.version)
    assert [v.version for v in rows] == [0, 1, 2]


def test_invalid_judge_output_is_retried_once(session, embedder, settings):
    v = adjudicate(session, "CLM-RICHAT-001", ScriptedJudgeLLM(bad_times=1), embedder, settings)
    assert v["status"] == "graded"


def test_persistently_invalid_judge_goes_to_review(session, embedder, settings):
    v = adjudicate(session, "CLM-RICHAT-001", ScriptedJudgeLLM(bad_times=2), embedder, settings)
    assert v["status"] == "needs_review" and v["needs_review"] is True


def test_extract_matches_existing_and_creates_new(session, embedder, llm, settings):
    text = ("The Richat Structure in Mauritania is the site of Plato's Atlantis. "
            "Stonehenge was built as a calendar for predicting lunar eclipses.")
    out = extract_claims(session, text, llm, embedder, settings)
    assert out[0]["matched"] and out[0]["claim_id"] == "CLM-RICHAT-001"
    assert not out[1]["matched"] and out[1]["claim_id"].startswith("CLM-USR-")
    assert session.get(Claim, out[1]["claim_id"]) is not None


def test_new_claim_without_evidence_needs_evidence(session, embedder, llm, settings):
    session.query(Chunk).delete()
    session.add(Claim(claim_id="CLM-USR-x", text="Stonehenge predicts eclipses.", claim_type="empirical_world", created_by="user"))
    session.commit()
    v = adjudicate(session, "CLM-USR-x", llm, embedder, settings)
    assert v["status"] == "needs_evidence" and v["grade"] is None
