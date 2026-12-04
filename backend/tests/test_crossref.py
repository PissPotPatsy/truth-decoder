"""Crossref as a no-key fallback for searching, and as a second retraction check."""
import httpx

from app.config import Settings
from app.models import EvidenceItem, Source
from app.scholarly import Scholarly
from app.verify import verify_sources

CR_ITEM = {"DOI": "10.1130/G21542.1", "title": ["Resolving the Richat enigma: Doming and hydrothermal karstification above an alkaline complex"],
           "issued": {"date-parts": [[2005]]}, "type": "journal-article", "container-title": ["Geology"],
           "author": [{"given": "Guillaume", "family": "Matton"}], "is-referenced-by-count": 60,
           "abstract": "<jats:p>The rings are <jats:italic>eroded</jats:italic> strata.</jats:p>"}


def handler(seen):
    def h(req):
        seen.append(str(req.url))
        u = str(req.url)
        if "api.openalex.org/works/doi:" in u:
            return httpx.Response(200, json={"id": "W1", "doi": "https://doi.org/10.1037/a0021524", "display_name": "Feeling the future: Experimental evidence for anomalous retroactive influences on cognition and affect",
                                             "publication_year": 2011, "type": "article", "is_retracted": False})
        if "api.openalex.org" in u:
            return httpx.Response(429, json={"error": "Rate limit exceeded"})
        if "api.crossref.org/works" in u and "updates" in u:
            return httpx.Response(200, json={"message": {"items": [{"DOI": "10.1037/notice", "type": "journal-article",
                                                                       "update-to": [{"DOI": "10.1037/a0021524", "type": "retraction"}]}]}})
        if "api.crossref.org/works" in u:
            return httpx.Response(200, json={"message": {"items": [CR_ITEM]}})
        return httpx.Response(404)
    return h


def _sch(seen):
    return Scholarly(Settings.from_env(overrides={"contact_email": "me@example.org"}), http=httpx.Client(transport=httpx.MockTransport(handler(seen))))


def test_search_falls_back_to_crossref():
    seen = []
    res = _sch(seen).search("richat structure geology")
    c = res["candidates"][0]
    assert res["service"] == "Crossref" and c["origin"] == "crossref"
    assert c["doi"] == "10.1130/G21542.1" and c["venue"] == "Geology" and c["kind"] == "peer_review"
    assert c["abstract"] == "The rings are eroded strata." and c["authors"] == ["Guillaume Matton"] and c["year"] == 2005
    assert any("mailto=me%40example.org" in u for u in seen if "crossref" in u)


def test_crossref_retraction_notice_is_detected():
    assert _sch([]).crossref_retracted("10.1037/a0021524") is True


def test_verify_uses_both_retraction_checks(session):
    report = verify_sources(session, _sch([]), source_ids=["S-bem-2011"])
    assert report["retracted"] == 1 and session.get(EvidenceItem, "EV-precog-bem").tier == 6
    assert "Crossref" in session.get(Source, "S-bem-2011").verify_note


def test_verify_title_search_falls_back(session):
    session.get(Source, "S-matton-2005").doi = None
    report = verify_sources(session, _sch([]), source_ids=["S-matton-2005"])
    assert report["suggested"] == 1
    assert session.get(Source, "S-matton-2005").external_ids["suggested_doi"] == "10.1130/G21542.1"


def test_scout_reports_the_service(tmp_path):
    from fastapi.testclient import TestClient
    from app.embed import HashEmbedder
    from app.llm import FakeLLM
    from app.main import create_app

    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    with TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder(), scholarly=_sch([]))) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/scout").json()
        assert r["service"] == "Crossref" and r["candidates"]


def test_crossref_abstract_heading_is_removed():
    from app.scholarly import crossref_to_candidate

    c = crossref_to_candidate({"DOI": "10.1234/x", "title": ["T"], "abstract": "<jats:title>Abstract</jats:title><jats:p>Many have tagged it.</jats:p>"})
    assert c["abstract"] == "Many have tagged it."


def test_titles_and_venues_lose_html_entities_and_tags():
    from app.scholarly import crossref_to_candidate
    c = crossref_to_candidate({"DOI": "10.1/x", "title": ["Weathering of <i>limestone</i> beds"],
                               "container-title": ["Mining Sciences &amp; Geomechanics Abstracts"]})
    assert c["title"] == "Weathering of limestone beds" and c["venue"] == "Mining Sciences & Geomechanics Abstracts"
