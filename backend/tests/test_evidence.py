"""Loop 1: adding evidence by hand, and migrating older databases."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.config import Settings
from app.db import init_db
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app


def _client(tmp_path):
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    return TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder()))


NEW_SOURCE = {"title": "A test geology paper", "authors": ["A. Geologist"], "year": 2020, "doi": "10.1234/abc.5",
              "kind": "peer_review", "layer": "counter"}


def test_older_database_gains_new_columns(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    eng = create_engine(url)
    with eng.begin() as con:
        con.execute(text("CREATE TABLE source (source_id VARCHAR PRIMARY KEY, kind VARCHAR, layer VARCHAR, title TEXT)"))
    init_db(eng)
    cols = {c["name"] for c in inspect(eng).get_columns("source")}
    assert {"is_retracted", "external_ids", "verified_at", "cited_by_count"} <= cols


def test_add_evidence_with_new_source(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/evidence", json={
            "source": NEW_SOURCE, "stance": "refutes", "tier": 2,
            "summary": "Field mapping finds the rings are eroded sedimentary layers, not built walls."})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["source_id"] == "S-doi-10-1234-abc-5"
        detail = c.get("/api/claims/CLM-RICHAT-001").json()
        assert any(e["evidence_id"] == body["evidence_id"] for e in detail["evidence"])


def test_add_evidence_reuses_existing_source(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/claims/CLM-GT43-001/evidence", json={
            "source_id": "S-holliday-2023", "stance": "refutes", "tier": 1,
            "summary": "The review rejects the impact hypothesis that the pillar reading depends on."})
        assert r.status_code == 200 and r.json()["source_id"] == "S-holliday-2023"


def test_tier_follows_the_kind_of_evidence_not_the_venue(tmp_path):
    with _client(tmp_path) as c:
        # A measurement published outside a journal counts as a measurement.
        r = c.post("/api/claims/CLM-RICHAT-001/evidence", json={
            "source": NEW_SOURCE | {"kind": "self_published", "doi": None, "title": "Independent drone survey of the rings"},
            "stance": "refutes", "evidence_type": "measurement",
            "summary": "A drone elevation survey maps the rings as tilted sedimentary layers."}).json()
        assert r["tier"] == 2 and r["evidence_type"] == "measurement"
        # An argument published in a journal is still an argument.
        r = c.post("/api/claims/CLM-RICHAT-001/evidence", json={
            "source": NEW_SOURCE | {"doi": "10.1234/opinion.1", "title": "An editorial on Atlantis"},
            "stance": "refutes", "evidence_type": "argument", "summary": "An editorial argues the identification is implausible."}).json()
        assert r["tier"] == 5


def test_legacy_tier_input_maps_to_a_type(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/evidence", json={
            "source_id": "S-holliday-2023", "stance": "refutes", "tier": 3, "summary": "A review of the boundary layer data."}).json()
        assert r["tier"] == 3 and r["evidence_type"] == "analysis"


def test_retracted_source_is_downgraded(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/claims/CLM-RICHAT-001/evidence", json={
            "source": NEW_SOURCE | {"is_retracted": True, "doi": "10.9999/retracted"},
            "stance": "supports", "evidence_type": "measurement", "summary": "Claims to find masonry in the rings."}).json()
        assert r["tier"] == 6 and any("retracted" in n.lower() for n in r["notes"])


def test_bad_evidence_is_rejected(tmp_path):
    with _client(tmp_path) as c:
        ok = {"source_id": "S-holliday-2023", "stance": "refutes", "tier": 2, "summary": "A valid summary sentence."}
        assert c.post("/api/claims/CLM-NOPE/evidence", json=ok).status_code == 404
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json=ok | {"stance": "maybe"}).status_code == 422
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json=ok | {"tier": 9}).status_code == 422
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json=ok | {"evidence_type": "vibes"}).status_code == 422
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json=ok | {"source_id": "S-nope"}).status_code == 404
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json={k: v for k, v in ok.items() if k != "source_id"}).status_code == 422
