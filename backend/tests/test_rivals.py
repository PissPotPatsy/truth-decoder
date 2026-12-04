"""Both accounts on trial: each contested topic has an alternative and an orthodox claim, graded on one scale."""
from fastapi.testclient import TestClient

from app.config import Settings
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app


def _client(tmp_path):
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    return TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder()))


def test_every_rival_pair_joins_alternative_and_orthodox_on_one_topic(gold):
    claims = {c["claim_id"]: c for c in gold["claims"]}
    pairs = [e for e in gold["edges"] if e["rel"] == "RIVAL_OF"]
    assert len(pairs) >= 8
    for e in pairs:
        a, b = claims[e["src"]], claims[e["dst"]]
        assert {a["stance"], b["stance"]} == {"alternative", "orthodox"}, e
        assert a["topic"] and a["topic"] == b["topic"], e


def test_every_claim_has_a_stance(gold):
    assert all(c["stance"] in {"alternative", "orthodox", "neutral"} for c in gold["claims"])


def test_claim_detail_shows_the_rival(tmp_path):
    with _client(tmp_path) as c:
        d = c.get("/api/claims/CLM-SPHINX-001").json()
        assert d["claim"]["stance"] == "alternative"
        rival = d["rivals"][0]
        assert rival["claim_id"] == "CLM-ORTH-SPHINX" and rival["stance"] == "orthodox" and rival["grade"]
        back = c.get("/api/claims/CLM-ORTH-SPHINX").json()["rivals"][0]
        assert back["claim_id"] == "CLM-SPHINX-001"


def test_dashboard_has_head_to_head(tmp_path):
    with _client(tmp_path) as c:
        d = c.get("/api/dashboard").json()
        h2h = d["head_to_head"]
        assert len(h2h) >= 8
        for row in h2h:
            assert row["alternative"]["stance"] == "alternative" and row["orthodox"]["stance"] == "orthodox"
            assert row["alternative"]["grade"] and row["orthodox"]["grade"]
        assert all("stance" in r for r in d["claims"])


def test_rival_appears_in_dossier(tmp_path):
    with _client(tmp_path) as c:
        md = c.get("/api/claims/CLM-YDIH-001/dossier.md").text
        assert "## The rival account" in md and "meltwater" in md
