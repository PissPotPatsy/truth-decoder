from fastapi.testclient import TestClient

from app.config import Settings
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import GOLD_PATH, create_app
from app.seed import load_gold

GOLD = load_gold(GOLD_PATH)


def _client(tmp_path):
    settings = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake", "autoseed": True})
    return TestClient(create_app(settings=settings, llm=FakeLLM(), embedder=HashEmbedder()))


def test_health_reports_mode(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/api/health").json()
        assert r["mode"] == "fake" and r["claims"] >= 25


def test_claim_detail_has_evidence_and_gold(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/api/claims/CLM-YDIH-001").json()
        assert r["gold"]["grade"] == "plausible_contested"
        assert any(e["evidence_id"] == "EV-ydih-holliday" for e in r["evidence"])
        assert r["latest"]["version"] == 0


def test_unknown_claim_is_404(tmp_path):
    with _client(tmp_path) as c:
        assert c.get("/api/claims/CLM-NOPE").status_code == 404


def test_decode_returns_claims_with_verdicts(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/decode", json={"text": "The Richat Structure in Mauritania is the site of Plato's Atlantis."}).json()
        assert r["claims"][0]["claim_id"] == "CLM-RICHAT-001"
        assert r["claims"][0]["verdict"]["grade"] == "contradicted"


def test_lexicon_listed(tmp_path):
    with _client(tmp_path) as c:
        assert len(c.get("/api/lexicon").json()) >= 10


def test_ui_is_served(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/")
        assert r.status_code == 200 and "Truth-Decoder" in r.text


def test_dashboard_summarises_the_archive(tmp_path):
    with _client(tmp_path) as c:
        d = c.get("/api/dashboard").json()
        assert d["totals"]["claims"] == len(GOLD["claims"]) and d["totals"]["sources"] == len(GOLD["sources"])
        assert d["totals"]["evidence"] == len(GOLD["evidence"])
        assert sum(d["grade_counts"].values()) == len(GOLD["claims"])
        assert d["anomalies"]["total"] == len(GOLD["anomalies"])
        assert d["grade_counts"]["documented"] == sum(c["gold"]["grade"] == "documented" for c in GOLD["claims"])
        assert {"src": "CLM-GT43-001", "dst": "CLM-YDIH-001"} in d["edges"]
        assert set(d["layers"]) <= {"advocate", "counter", "primary", "neutral"}
        assert d["tiers"]["1"] >= 1 and d["tiers"]["2"] >= 10
        first = d["claims"][0]
        assert {"claim_id", "text", "cluster", "grade", "confidence", "needs_review"} <= set(first)
