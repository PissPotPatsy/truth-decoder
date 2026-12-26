"""Small defects the last review of the December 2026 audit found."""
import json

import pytest
from fastapi.testclient import TestClient

from app import seed
from app.main import GOLD_PATH, _check_doi, create_app
from app.models import Claim, EvidenceItem
from app.pipeline.adjudicate import _disagreement
from app.seed import load_gold, sync_gold


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.mark.parametrize("typed", ["10.1234/abc.5", "HTTPS://DOI.ORG/10.1234/abc.5", "https://dx.doi.org/10.1234/abc.5", "http://doi.org/10.1234/abc.5", " DOI: 10.1234/abc.5 "])
def test_a_doi_is_read_however_it_is_written(typed):
    assert _check_doi(typed) == "10.1234/abc.5"


def test_unsupported_with_nothing_either_way_is_flagged_like_the_other_grades():
    items = [{"stance": "qualifies", "tier": 3}]
    assert all(_disagreement(g, items) for g in ("established", "documented", "contradicted", "unsupported"))
    assert _disagreement("unsupported", [{"stance": "refutes", "tier": 3}]) is None


def _file(client, **change):
    body = {"source": {"title": "A test source", "kind": "book", "layer": "advocate"}, "stance": "supports", "evidence_type": "argument",
            "summary": "A plain summary of the case."} | change
    return client.post("/api/claims/CLM-SPHINX-001/evidence", json=body)


def test_a_blank_summary_is_refused(client):
    assert _file(client, summary=" " * 12).status_code == 422
    assert _file(client).status_code == 200


def test_filing_the_same_text_with_another_stance_says_so(client):
    assert _file(client).status_code == 200
    again = _file(client, stance="refutes")
    assert again.status_code == 422 and "already filed" in again.json()["detail"]
    assert _file(client).status_code == 200  # sending the same thing twice is harmless


def test_a_blank_subject_is_refused_before_anything_is_looked_up(client):
    assert client.get("/api/subject/outside", params={"q": "   "}).status_code == 422


def test_a_claim_whose_meaning_changed_is_a_new_claim(session):
    """Evidence filed on 'acoustic levitation' must not end up under 'anti-gravity'."""
    first, now = load_gold(seed.BASELINE_PATH), json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    for model in (EvidenceItem, Claim):
        session.query(model).filter(model.claim_id == "CLM-THOTH-003").delete()
    session.commit()
    if session.get(Claim, "CLM-THOTH-002") is None:
        old = next(c for c in first["claims"] if c["claim_id"] == "CLM-THOTH-002")
        session.add(seed._claim(old))
        session.commit()
    sync_gold(session, now)
    assert "acoustic levitation" in session.get(Claim, "CLM-THOTH-002").text
    assert "anti-gravity" in session.get(Claim, "CLM-THOTH-003").text
