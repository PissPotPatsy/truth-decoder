"""Loop 2: finding evidence in OpenAlex, Semantic Scholar citation contexts and published fact-checks."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app
from app.scholarly import Scholarly, ScholarlyError, rebuild_abstract

WORK = {"id": "https://openalex.org/W123", "doi": "https://doi.org/10.1130/G21542.1", "display_name": "Resolving the Richat enigma",
        "publication_year": 2005, "type": "article", "cited_by_count": 88, "is_retracted": False,
        "abstract_inverted_index": {"The": [0], "rings": [1], "are": [2], "eroded": [3], "strata.": [4]},
        "primary_location": {"source": {"display_name": "Geology", "type": "journal"}, "landing_page_url": "https://pubs.geoscienceworld.org/x"},
        "authorships": [{"author": {"display_name": "Guillaume Matton"}}]}
RETRACTED = WORK | {"id": "https://openalex.org/W999", "doi": "https://doi.org/10.1/r", "display_name": "Airburst at Tall el-Hammam", "is_retracted": True}


def handler(seen):
    def h(req: httpx.Request):
        seen.append(req)
        u = str(req.url)
        if "api.openalex.org/works/doi:" in u:
            return httpx.Response(200, json=WORK) if "g21542" in u.lower() else httpx.Response(404, json={})
        if "api.openalex.org/works" in u:
            return httpx.Response(200, json={"results": [WORK, RETRACTED]})
        if "semanticscholar.org" in u:
            return httpx.Response(200, json={"data": [
                {"contexts": ["Unlike Matton et al., we find no evidence of"], "intents": ["result"], "isInfluential": True,
                 "citingPaper": {"title": "A rebuttal", "year": 2015, "venue": "J. Geo", "citationCount": 3,
                                 "externalIds": {"DOI": "10.5/reb"}, "url": "https://s2/x"}},
                {"contexts": [], "citingPaper": {"title": "No context", "year": 2016}}]})
        if "openlibrary.org/search.json" in u:
            return httpx.Response(200, json={"docs": [{"key": "/works/OL1W", "title": "Voices of the Rocks", "subtitle": "A scientist looks at catastrophes",
                                                       "author_name": ["Robert M. Schoch"], "first_publish_year": 1999, "publisher": ["Harmony"]}]})
        if "factchecktools" in u:
            return httpx.Response(200, json={"claims": [{"text": "The Sphinx is 12,000 years old", "claimReview": [
                {"publisher": {"name": "Some Checker", "site": "checker.org"}, "url": "https://checker.org/sphinx",
                 "title": "Is the Sphinx older than thought?", "reviewDate": "2024-05-01T00:00:00Z", "textualRating": "False"}]}]})
        return httpx.Response(404)
    return h


@pytest.fixture
def seen():
    return []


@pytest.fixture
def scholarly(seen):
    s = Settings.from_env(overrides={"contact_email": "me@example.org"})
    return Scholarly(s, http=httpx.Client(transport=httpx.MockTransport(handler(seen))))


def _client(tmp_path, scholarly):
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    return TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder(), scholarly=scholarly))


def test_rebuild_abstract():
    assert rebuild_abstract({"b": [1], "a": [0, 2]}) == "a b a"
    assert rebuild_abstract(None) == ""


def test_openalex_search_maps_works(scholarly, seen, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "oa-key")
    cands = scholarly.openalex_search("richat structure geology")
    assert cands[0]["doi"] == "10.1130/G21542.1" and cands[0]["kind"] == "peer_review"
    assert cands[0]["abstract"] == "The rings are eroded strata." and cands[0]["venue"] == "Geology"
    assert cands[1]["is_retracted"] is True
    assert seen[-1].headers["authorization"] == "Bearer oa-key"
    assert "mailto" not in str(seen[-1].url)  # OpenAlex ignores it, so the address stays here


def test_citing_contexts_keep_only_cited_sentences(scholarly, seen, monkeypatch):
    monkeypatch.setenv("SEMANTIC_SCHOLAR_API_KEY", "s2-key")
    cands = scholarly.citing_contexts("10.1130/G21542.1")
    assert len(cands) == 1 and cands[0]["context"].startswith("Unlike Matton")
    assert cands[0]["doi"] == "10.5/reb" and cands[0]["origin"] == "citation"
    assert seen[-1].headers["x-api-key"] == "s2-key"


def test_factchecks_need_a_key(scholarly, monkeypatch):
    monkeypatch.delenv("GOOGLE_FACTCHECK_API_KEY", raising=False)
    with pytest.raises(ScholarlyError, match="GOOGLE_FACTCHECK_API_KEY"):
        scholarly.factchecks("sphinx age")
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "fc")
    c = scholarly.factchecks("sphinx age")[0]
    assert c["kind"] == "fact_check" and c["venue"] == "Some Checker" and "Rated False" in c["context"]


def test_scout_endpoint_searches_both_ways_and_dedupes(tmp_path, scholarly, seen):
    with _client(tmp_path, scholarly) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/scout").json()
        assert {q["aim"] for q in r["queries"]} == {"support", "challenge", "independent"}
        assert len(r["candidates"]) == 3  # the same two works for every query, deduplicated, plus one book
        assert r["candidates"][1]["is_retracted"] is True
        book = r["candidates"][2]
        assert book["kind"] == "book" and book["aim"] == "independent" and book["title"].startswith("Voices of the Rocks:")
        assert "Open Library" in r["service"]


def test_book_search_failure_doesnt_sink_the_scout(tmp_path, seen):
    def h(req):
        return httpx.Response(503) if "openlibrary" in str(req.url) else handler(seen)(req)
    sch = Scholarly(Settings.from_env(), http=httpx.Client(transport=httpx.MockTransport(h)))
    with _client(tmp_path, sch) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/scout").json()
        assert len(r["candidates"]) == 2 and r["notes"] and "Open Library" in r["notes"][0]


def test_assess_caps_tier_and_handles_retraction(tmp_path, scholarly):
    with _client(tmp_path, scholarly) as c:
        cand = c.post("/api/claims/CLM-RICHAT-001/scout").json()["candidates"]
        a = c.post("/api/claims/CLM-RICHAT-001/assess", json=cand[0]).json()
        assert a["stance"] in {"supports", "refutes", "qualifies", "context"}
        assert a["evidence_type"] in {"replicated", "measurement", "analysis", "primary_text", "argument", "testimony"}
        assert a["layer"] in {"advocate", "counter", "neutral"}
        r = c.post("/api/claims/CLM-RICHAT-001/assess", json=cand[1]).json()
        assert r["tier"] == 6 and any("retracted" in n.lower() for n in r["notes"])


def test_citing_endpoint_needs_a_doi(tmp_path, scholarly):
    with _client(tmp_path, scholarly) as c:
        assert c.get("/api/sources/S-schoch-1991/citing").status_code == 422  # gold source with no DOI
        assert c.get("/api/sources/S-holliday-2023/citing").status_code == 200


def test_scholarly_outage_is_explained(tmp_path):
    broken = Scholarly(Settings.from_env(), http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))))
    with _client(tmp_path, broken) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/scout")
        assert r.status_code == 502 and "OpenAlex" in r.json()["detail"]


def test_a_book_found_by_the_scout_can_be_filed(tmp_path, scholarly):
    with _client(tmp_path, scholarly) as c:
        book = next(x for x in c.post("/api/claims/CLM-SPHINX-001/scout").json()["candidates"] if x["kind"] == "book")
        r = c.post("/api/claims/CLM-SPHINX-001/evidence", json={
            "source": {"title": book["title"], "authors": book["authors"], "year": book["year"], "url": book["url"], "kind": "book", "layer": "advocate"},
            "stance": "supports", "evidence_type": "argument", "summary": "Schoch sets out the weathering case for an older Sphinx at book length.",
            "origin": book["origin"]})
        assert r.status_code == 200, r.text
        assert r.json()["tier"] == 5
