"""The owner's re-grading of 26 December 2026: grades, the evidence behind them, and how they reach archives already in use."""
import copy
import json
from pathlib import Path

import pytest

from app.db import init_db, make_engine, make_session_factory
from app.evidence import add_evidence
from app.export import claim_dossier
from app.models import Claim, EvidenceItem, GoldSnapshot, Verdict
from app.pipeline.confidence import MAX_ADJUST, rubric_confidence
from app.seed import BASELINE_PATH, load_gold, seed, sync_gold

GOLD = json.loads((Path(__file__).parents[1] / "seed" / "gold_set.json").read_text(encoding="utf-8"))
CLM = {c["claim_id"]: c for c in GOLD["claims"]}
EV = {e["evidence_id"]: e for e in GOLD["evidence"]}


def _v0(session, claim_id):
    session.expire_all()
    return session.query(Verdict).filter_by(claim_id=claim_id, version=0).one()


# ---------------------------------------------------------------- a changed grade says when and why
def _regraded(gold, claim_id="CLM-SITCHIN-001"):
    new = copy.deepcopy(gold)
    g = next(c for c in new["claims"] if c["claim_id"] == claim_id)["gold"]
    old = {"grade": g["grade"], "confidence": g["confidence"]}
    g |= {"grade": "unsupported", "confidence": 0.7, "changes": [{"at": "2026-11-02", "from": old, "to": {"grade": "unsupported", "confidence": 0.7}, "why": "A new study was filed."}]}
    return new


def test_a_changed_grade_tells_its_date_and_reason(session, gold):
    assert _v0(session, "CLM-SITCHIN-001").notes == []
    sync_gold(session, _regraded(gold))
    v = _v0(session, "CLM-SITCHIN-001")
    assert (v.grade, v.confidence) == ("unsupported", 0.7)
    line = "2 November 2026: changed from Contradicted (confidence 0.90) to Unsupported (confidence 0.70). A new study was filed."
    assert v.notes == [line]
    assert v.judged_at.date().isoformat() == "2026-11-02"
    assert line in claim_dossier(session, "CLM-SITCHIN-001")


def test_a_change_of_confidence_alone_says_so(session, gold):
    new = _regraded(gold)
    g = next(c for c in new["claims"] if c["claim_id"] == "CLM-SITCHIN-001")["gold"]
    g["grade"] = g["changes"][0]["to"]["grade"] = "contradicted"
    sync_gold(session, new)
    assert _v0(session, "CLM-SITCHIN-001").notes == ["2 November 2026: confidence changed from 0.90 to 0.70; the grade stays Contradicted. A new study was filed."]


def test_the_change_note_is_added_once(session, gold):
    new = _regraded(gold)
    assert sync_gold(session, new)["regraded"] == 1
    assert sync_gold(session, new)["regraded"] == 0


# ---------------------------------------------------------------- the grades the owner chose
GRADES = {  # claim: (grade before, confidence before, grade now, confidence now)
    "CLM-STARGATE-EFF": ("unsupported", 0.8, "unsupported", 0.65),
    "CLM-PSI-PRECOG": ("unsupported", 0.85, "contradicted", 0.8),
    "CLM-STARE-001": ("plausible_contested", 0.5, "plausible_contested", 0.55),
    "CLM-ORTH-STARE": ("plausible_contested", 0.5, "plausible_contested", 0.55),
    "CLM-PSI-GANZ": ("plausible_contested", 0.6, "plausible_contested", 0.65),
    "CLM-ORTH-GANZ": ("speculative", 0.5, "speculative", 0.65),
    "CLM-EGRAV-001": ("contradicted", 0.85, "contradicted", 0.8),
    "CLM-KYKEON-001": ("speculative", 0.7, "speculative", 0.7),
    "CLM-STONEDAPE-001": ("speculative", 0.7, "speculative", 0.6),
    "CLM-DMT-PINEAL": ("unsupported", 0.75, "unsupported", 0.75),
    "CLM-ORTH-DMT": ("speculative", 0.45, "speculative", 0.65),
    "CLM-FBT-001": ("established", 0.75, "plausible_contested", 0.65),
    "CLM-YDIH-001": ("plausible_contested", 0.55, "plausible_contested", 0.55),
    "CLM-ORTH-YD": ("plausible_contested", 0.55, "plausible_contested", 0.55),
    "CLM-RICHAT-001": ("contradicted", 0.9, "contradicted", 0.8),
    "CLM-ORTH-RICHAT": ("established", 0.85, "established", 0.85),
    "CLM-KYB-001": ("contradicted", 0.85, "contradicted", 0.75),
    "CLM-VASES-001": ("plausible_contested", 0.55, "plausible_contested", 0.55),
    "CLM-ORTH-VASES": ("plausible_contested", 0.55, "plausible_contested", 0.55),
    "CLM-SPHINX-001": ("plausible_contested", 0.5, "plausible_contested", 0.5),
    "CLM-ORTH-SPHINX": ("plausible_contested", 0.55, "plausible_contested", 0.5),
    "CLM-GT43-001": ("speculative", 0.55, "speculative", 0.6),
    "CLM-ORTH-GT43": ("speculative", 0.5, "speculative", 0.6),
}


@pytest.mark.parametrize("claim_id", GRADES)
def test_the_grade_is_the_owners_and_any_change_is_dated(claim_id):
    g = CLM[claim_id]["gold"]
    before, now = GRADES[claim_id][:2], GRADES[claim_id][2:]
    assert (g["grade"], g["confidence"]) == now
    changes = g.get("changes", [])
    assert len(changes) == (before != now)
    for c in changes:
        assert c["at"] == "2026-12-26" and len(c["why"]) > 30
        assert tuple(c["from"].values()) == before and tuple(c["to"].values()) == now


@pytest.mark.parametrize("claim_id, stance, evidence", [
    ("CLM-STARGATE-EFF", "supports", ["EV-sg-may-1996"]),
    ("CLM-PSI-PRECOG", "refutes", ["EV-precog-walleczek", "EV-precog-schlitz"]),
    ("CLM-STARE-001", "supports", ["EV-stare-scopesthesia"]),
    ("CLM-ORTH-STARE", "qualifies", ["EV-ost-scopesthesia"]),  # against learning, but sounds could have given clues
    ("CLM-PSI-GANZ", "qualifies", ["EV-ganz-wiseman-watt"]),
    ("CLM-ORTH-GANZ", "supports", ["EV-oga-wiseman-watt"]),
    ("CLM-EGRAV-001", "refutes", ["EV-egrav-talley-steady"]),
    ("CLM-EGRAV-001", "supports", ["EV-egrav-talley-breakdown", "EV-egrav-exodus"]),
    ("CLM-KYKEON-001", "refutes", ["EV-kykeon-clinton"]),
    ("CLM-DMT-PINEAL", "qualifies", ["EV-dmt-palner", "EV-dmt-dean-arrest"]),
    ("CLM-ORTH-DMT", "supports", ["EV-odmt-palner"]),
    ("CLM-YDIH-001", "supports", ["EV-ydih-hallscave", "EV-ydih-icemargin", "EV-ydih-howard"]),
    ("CLM-YDIH-001", "qualifies", ["EV-ydih-retr-baffin", "EV-ydih-retr-quartz"]),
    ("CLM-ORTH-YD", "supports", ["EV-oyd-wu", "EV-oyd-blind"]),
    ("CLM-ORTH-YD", "refutes", ["EV-oyd-nanayobo", "EV-oyd-hallscave"]),
    ("CLM-RICHAT-001", "supports", ["EV-richat-kelley"]),
    ("CLM-RICHAT-001", "qualifies", ["EV-richat-lakes"]),  # filed like the other finds of water there
    ("CLM-RICHAT-001", "refutes", ["EV-richat-platotext", "EV-richat-richter"]),
    ("CLM-ORTH-RICHAT", "supports", ["EV-ori-abdeina", "EV-ori-sedigh"]),
    ("CLM-KYB-001", "qualifies", ["EV-kyb-bull", "EV-kyb-jasnow"]),
    ("CLM-VASES-001", "supports", ["EV-vases-arf-inside"]),
    ("CLM-VASES-001", "refutes", ["EV-vases-replicas"]),
    ("CLM-ORTH-VASES", "refutes", ["EV-ov-arf-inside"]),
    ("CLM-ORTH-VASES", "qualifies", ["EV-ov-gerdes-data"]),
    ("CLM-SPHINX-001", "refutes", ["EV-sphinx-lacovara"]),
    ("CLM-SPHINX-001", "qualifies", ["EV-sphinx-reader2026"]),
    ("CLM-ORTH-SPHINX", "supports", ["EV-osph-lacovara"]),
    ("CLM-ORTH-SPHINX", "refutes", ["EV-osph-reader", "EV-osph-reader2026"]),
    ("CLM-ORTH-GT43", "supports", ["EV-ogt-zavalii"]),
])
def test_new_evidence_is_filed_and_cited(claim_id, stance, evidence):
    for ev_id in evidence:
        assert (EV[ev_id]["claim_id"], EV[ev_id]["stance"]) == (claim_id, stance)
        assert f"[{ev_id}]" in CLM[claim_id]["gold"]["rationale"]


def test_the_2025_precognition_study_is_not_counted_as_independent():
    assert EV["EV-precog-walleczek"]["evidence_type"] == "measurement"  # it shares an author and a method with the 10-lab test


def test_precognition_is_three_claims():
    alt, orth = CLM["CLM-PSI-PRESENT"], CLM["CLM-ORTH-PRESENT"]
    assert CLM["CLM-PSI-PRECOG"]["text"] == "Bem's experiments show that people can sense future events."
    assert (alt["stance"], alt["gold"]["grade"], alt["gold"]["confidence"]) == ("alternative", "plausible_contested", 0.55)
    assert (orth["stance"], orth["gold"]["grade"], orth["gold"]["confidence"]) == ("orthodox", "speculative", 0.65)
    assert alt["topic"] == orth["topic"]
    assert [(e["src"], e["dst"]) for e in GOLD["edges"] if e["rel"] == "RIVAL_OF" and "CLM-PSI-PRESENT" in e.values()] == [("CLM-PSI-PRESENT", "CLM-ORTH-PRESENT")]
    assert {e["claim_id"] for e in GOLD["evidence"] if e["source_id"] == "S-mossbridge-2012"} == {"CLM-PSI-PRESENT", "CLM-ORTH-PRESENT"}


def test_only_approved_rivals_are_in():
    assert not {"CLM-ORTH-PRECOG", "CLM-ORTH-REMOTE", "CLM-ORTH-EGRAV", "CLM-ORTH-KYKEON"} & set(CLM)


def test_the_dmt_anomaly_no_longer_calls_it_established():
    a = next(x for x in GOLD["anomalies"] if x["anomaly_id"] == "ANOM-ENDOGENOUS-DMT")
    assert "established" not in a["status_note"] and "2026" in a["status_note"]
    assert "S-palner-2026" in a["source_ids"]


def test_the_2026_remote_viewing_reanalysis_gives_both_its_answers():
    assert "second method still finds a small one" in EV["EV-sg-bierman"]["summary"]
    for ev_id in ("EV-ganz-qrp", "EV-oga-qrp"):
        assert "In 2026 two of the authors" in EV[ev_id]["summary"]


def test_no_confidence_is_above_what_the_rubric_allows_for_a_regraded_claim():
    """The rubric's figure plus the most a judge may add. The Kybalion's was above it."""
    src = {s["source_id"]: s for s in GOLD["sources"]}
    for claim_id in [*GRADES, "CLM-PSI-PRESENT", "CLM-ORTH-PRESENT"]:
        g = CLM[claim_id]["gold"]
        items = [{"id": e["evidence_id"], "stance": e["stance"], "tier": e["tier"], "source_id": e["source_id"],
                  "needs_verification": src[e["source_id"]].get("needs_verification")} for e in GOLD["evidence"] if e["claim_id"] == claim_id]
        assert g["confidence"] <= rubric_confidence(g["grade"], items) + MAX_ADJUST + 1e-9, claim_id


def _sources(claim_id):
    return {e["source_id"] for e in GOLD["evidence"] if e["claim_id"] == claim_id}


def test_the_same_studies_are_on_both_sides():
    """A study that bears on both accounts is filed on both, whichever one it helps."""
    assert {"S-wolbach-2018", "S-holliday-blind-2016", "S-daulton-2016", "S-pigati-2012"} <= _sources("CLM-ORTH-YD") & _sources("CLM-YDIH-001")
    for a, b, shared in [("CLM-YDIH-001", "CLM-ORTH-YD", {"S-moore-halls-cave-2026", "S-kennett-greenland-2026", "S-shelekhova-2026", "S-wu-2025", "S-howard-2026"}),
                         ("CLM-VASES-001", "CLM-ORTH-VASES", {"S-vankerkwyk-2026", "S-gerdes-data-2025", "S-fomitchev-replicas-2026"}),
                         ("CLM-SPHINX-001", "CLM-ORTH-SPHINX", {"S-reader-2026", "S-lacovara-2027"})]:
        assert shared <= _sources(a) & _sources(b), (a, b)


def test_both_2026_retractions_are_filed_with_the_authors_reply():
    for ev_id in ("EV-ydih-retr-baffin", "EV-ydih-retr-quartz"):
        assert "Eight authors disagreed" in EV[ev_id]["summary"] and "doesn't allege fabrication" in EV[ev_id]["summary"]
    assert "different event" in EV["EV-ydih-retraction"]["summary"]


def test_lecompte_and_the_swedish_team_are_described_in_full():
    for ev_id in ("EV-ydih-lecompte", "EV-oyd-lecompte"):
        assert "co-author on the impact team's later papers" in EV[ev_id]["summary"]
    for ev_id in ("EV-ydih-sweden", "EV-oyd-sweden"):
        assert "another eruption can't be ruled out" in EV[ev_id]["summary"]


def test_every_new_source_can_be_looked_up():
    first = {s["source_id"] for s in load_gold(BASELINE_PATH)["sources"]}
    for s in GOLD["sources"]:
        if s["source_id"] not in first and s["kind"] != "primary_text":
            assert s.get("doi") or s.get("url"), s["source_id"]


# ---------------------------------------------------------------- archives already in use
def _used_archive(engine_url, gold_first):
    engine = make_engine(engine_url)
    init_db(engine)
    session = make_session_factory(engine)()
    seed(session, gold_first)
    return session


def test_an_old_archive_takes_the_regrading_and_keeps_what_its_owner_filed():
    first = load_gold(BASELINE_PATH)
    session = _used_archive("sqlite://", first)
    session.query(GoldSnapshot).delete()  # archives from the first release have none
    mine = add_evidence(session, "CLM-PSI-PRECOG", {"source": {"title": "My own find", "kind": "peer_review", "layer": "advocate", "year": 2020, "url": "https://example.org/x"},
                                                    "stance": "supports", "evidence_type": "measurement", "summary": "A summary I wrote myself."})["evidence_id"]
    sphinx = next(e["evidence_id"] for e in first["evidence"] if e["claim_id"] == "CLM-SPHINX-001")
    session.get(EvidenceItem, sphinx).summary = "My own wording."
    session.add(Verdict(claim_id="CLM-PSI-PRECOG", version=1, status="graded", grade="speculative", confidence=0.5, rationale=[], judged_by="my:model"))
    session.commit()

    sync_gold(session, GOLD)
    session.expire_all()
    assert {c.claim_id for c in session.query(Claim)} >= set(CLM)
    for claim_id, c in CLM.items():
        v = _v0(session, claim_id)
        assert (v.grade, v.confidence) == (c["gold"]["grade"], c["gold"]["confidence"]), claim_id
        assert len(v.notes) == len(c["gold"].get("changes", []))
    assert session.get(EvidenceItem, mine).summary == "A summary I wrote myself."
    assert session.get(EvidenceItem, sphinx).summary == "My own wording."
    v1 = session.query(Verdict).filter_by(claim_id="CLM-PSI-PRECOG", version=1).one()
    assert (v1.grade, v1.confidence, v1.judged_by) == ("speculative", 0.5, "my:model")
    assert sync_gold(session, GOLD)["regraded"] == 0


def test_mossbridge_moves_to_the_new_claim_in_an_archive_that_already_has_it(session, gold):
    """The last release had it under Bem's claim; it must not stay behind there."""
    before = copy.deepcopy(gold)
    next(e for e in before["evidence"] if e["evidence_id"] == "EV-precog-mossbridge")["claim_id"] = "CLM-PSI-PRECOG"
    sync_gold(session, before)
    assert session.get(EvidenceItem, "EV-precog-mossbridge").claim_id == "CLM-PSI-PRECOG"
    sync_gold(session, gold)
    session.expire_all()
    assert session.get(EvidenceItem, "EV-precog-mossbridge").claim_id == "CLM-PSI-PRESENT"


# ---------------------------------------------------------------- figures in the documents
def test_documents_give_the_gold_sets_own_figures():
    root = Path(__file__).resolve().parents[2]
    readme, roadmap = ((root / p).read_text(encoding="utf-8") for p in ("README.md", "ROADMAP.md"))
    assert f"{len(GOLD['claims'])} claims, {len(GOLD['sources'])} sources and {len(GOLD['evidence'])} pieces of evidence" in readme
    flagged = sum(bool(s.get("needs_verification")) for s in GOLD["sources"])
    assert f"{flagged} of its {len(GOLD['sources'])} sources are marked" in readme
    assert f"{len(GOLD['claims'])} graded claims, {len(GOLD['sources'])} sources and {len(GOLD['evidence'])} pieces of evidence" in roadmap
    assert "waiting to be re-graded" not in readme + (root / "docs" / "RESEARCH.md").read_text(encoding="utf-8")
    judged = [c for c in GOLD["claims"] if c["gold"]["grade"] not in ("untestable", "fabricated_provenance")]
    assert f"takes about {3 * len(judged)}." in (root / "frontend" / "app.js").read_text(encoding="utf-8")
