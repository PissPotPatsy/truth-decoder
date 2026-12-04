"""Searching everything at once, and saved subjects that notice new material."""
import pytest
from fastapi.testclient import TestClient

from app import search, sites, subject_sources
from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app
from app.seed import seed


@pytest.fixture
def s(gold):
    engine = make_engine("sqlite://")
    init_db(engine)
    session = make_session_factory(engine)()
    seed(session, gold)
    sites.seed_sites(session, "curated")
    yield session
    session.close()


def outside(papers=("W1", "W2"), books=("/works/OL1W",), errors=None):
    return {"query": "x", "wikipedia": {"title": "Göbekli Tepe", "extract": "A site.", "wikidata": "Q1"},
            "wikidata": {"qid": "Q1", "label": "Göbekli Tepe", "facts": []},
            "papers": [{"id": f"https://openalex.org/{p}", "title": f"Paper {p}"} for p in papers],
            "books": [{"title": f"Book {b}", "url": f"https://openlibrary.org{b}"} for b in books],
            "old_texts": [], "independent": [], "errors": errors or {}}


def test_one_search_covers_claims_anomalies_sites_objects_sources_and_evidence(s):
    r = search.search_all(s, "gobekli")  # no accent typed
    types = {g["type"] for g in r["groups"]}
    assert {"claims", "anomalies", "sites", "objects", "sources"} <= types
    site = next(g for g in r["groups"] if g["type"] == "sites")["items"][0]
    assert site["title"] == "Göbekli Tepe" and site["route"].startswith("#/sites/")
    claim = next(g for g in r["groups"] if g["type"] == "claims")["items"][0]
    assert claim["route"].startswith("#/claim/") and "grade" in claim["meta"]
    src = next(g for g in r["groups"] if g["type"] == "sources")["items"][0]
    assert src["route"].startswith("#/claim/")  # a source opens the claim it is evidence for
    assert search.search_all(s, "antikythera mechanism")["groups"][0]["type"] == "objects"


def test_every_word_must_match_and_titles_rank_first(s):
    r = search.search_all(s, "sphinx erosion")
    for g in r["groups"]:
        for it in g["items"]:
            assert it["title"] and it["route"]
    assert search.search_all(s, "sphinx zzqx")["total"] == 0
    with pytest.raises(search.SearchError):
        search.search_all(s, "  ")


def test_snippet_cuts_around_the_match():
    text = "Start. " + "filler words here " * 20 + "the Bögli-Franke kinetics apply " + "more filler " * 20
    cut = search.snippet(text, ["bogli"], 90)
    assert "Bögli" in cut and cut.startswith("…") and cut.endswith("…") and len(cut) <= 95


def test_saved_subject_marks_new_papers_books_and_atlas_records(s):
    saved = search.save_subject(s, "Gobekli Tepe", None, outside())
    assert saved["qid"] == "Q1" and saved["title"] == "Göbekli Tepe" and saved["new_count"] == 0
    sub = s.get(search.Subject, saved["subject_id"])
    assert len(sub.snapshot["seen"]) == 3 and sub.snapshot["sites_seen"]
    sites.add_site(s, {"name": "Gobekli Tepe survey site 7", "lat": 37.27, "lon": 38.98, "kinds": ["enclosure"]})
    again = search.check_subject(s, sub, outside(papers=("W1", "W2", "W3")))
    assert "papers:https://openalex.org/W3" in again["new_items"]
    assert any(x.startswith("site:") for x in again["new_items"]) and again["new_count"] == 2
    # an outage keeps what that source held, and nothing it held reads as new later
    third = search.check_subject(s, sub, outside(papers=(), books=(), errors={"papers": "OpenAlex is down", "books": "down"}))
    assert third["new_count"] == 0 and len(sub.snapshot["outside"]["papers"]) == 3
    assert search.search_all(s, "gobekli", groups=["subjects"])["groups"][0]["items"][0]["meta"]["watch"] is True


def test_due_subjects_respects_the_interval(s):
    saved = search.save_subject(s, "Nabta Playa", None, outside())
    assert search.due_subjects(s, 0) == [] and search.due_subjects(s, 7) == []
    from datetime import timedelta
    sub = s.get(search.Subject, saved["subject_id"])
    sub.checked_at = sub.checked_at - timedelta(days=8)
    s.commit()
    assert [x.subject_id for x in search.due_subjects(s, 7)] == [saved["subject_id"]]


@pytest.fixture
def client(tmp_path, monkeypatch):
    calls = []

    def fake_gather(query, qid=None, email="", client=None):
        calls.append((query, qid, email))
        return outside(papers=("W1",) if len(calls) == 1 else ("W1", "W9"))
    monkeypatch.setattr(subject_sources, "gather", fake_gather)
    settings = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake",
                                            "sites_seed": "curated", "sites_refresh_days": 0, "subjects_check_days": 0})
    with TestClient(create_app(settings=settings, llm=FakeLLM(), embedder=HashEmbedder())) as c:
        c.calls = calls
        yield c


def test_search_and_subject_api(client):
    r = client.get("/api/search", params={"q": "sphinx"})
    assert r.status_code == 200 and r.json()["total"] > 0
    assert client.get("/api/search", params={"q": "sphinx", "groups": "sites"}).json()["groups"][0]["type"] == "sites"
    assert client.get("/api/search", params={"q": "  "}).status_code == 422
    o = client.get("/api/subject/outside", params={"q": "Gobekli Tepe"}).json()
    assert o["papers"][0]["title"] == "Paper W1" and o["sources"]["papers"] == "OpenAlex"
    client.get("/api/subject/outside", params={"q": "gobekli tepe"})  # cached: same subject, any case
    assert len(client.calls) == 1 and client.calls[0][2] == ""  # no contact address is sent unless one is configured
    made = client.post("/api/subjects", json={"query": "Gobekli Tepe", "notes": "Pillar 43"})
    assert made.status_code == 201 and len(client.calls) == 1
    sid = made.json()["subject_id"]
    assert client.get("/api/subjects/find", params={"q": "GOBEKLI tepe"}).json()["subject"]["subject_id"] == sid
    assert client.get("/api/subjects").json()["subjects"][0]["subject_id"] == sid
    checked = client.post(f"/api/subjects/{sid}/check").json()
    assert checked["new_items"] == ["papers:https://openalex.org/W9"]
    assert client.patch(f"/api/subjects/{sid}", json={"watch": False}).json()["watch"] is False
    assert client.delete(f"/api/subjects/{sid}").status_code == 204
    assert client.get(f"/api/subjects/{sid}").status_code == 404
