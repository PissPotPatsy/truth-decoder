"""Phase 5 security review: outside data must not become links, requests or instructions it shouldn't."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app
from app.pipeline.prompts import ADVOCATE_SYSTEM, CRITIC_SYSTEM, JUDGE_SYSTEM
from app.pipeline.scout import ASSESS_SYSTEM
from app.scholarly import Scholarly


def _client(tmp_path, scholarly=None):
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    return TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder(), scholarly=scholarly))


SRC = {"title": "A paper", "kind": "peer_review", "layer": "counter"}
EV = {"stance": "refutes", "tier": 2, "summary": "A sentence about the claim."}


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "  JAVASCRIPT:alert(1)", "file:///etc/passwd"])
def test_non_web_links_are_rejected(tmp_path, url):
    with _client(tmp_path) as c:
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json=EV | {"source": SRC | {"url": url}}).status_code == 422


@pytest.mark.parametrize("doi", ["10.1/x?select=*", "10.1/x#frag", "not-a-doi", "10.1/x y"])
def test_malformed_dois_are_rejected(tmp_path, doi):
    with _client(tmp_path) as c:
        assert c.post("/api/claims/CLM-RICHAT-001/evidence", json=EV | {"source": SRC | {"doi": doi}}).status_code == 422


def test_doi_is_escaped_in_requests():
    seen = []
    sch = Scholarly(Settings.from_env(), http=httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(404))))
    sch.openalex_by_doi("10.1000/a b")
    assert "a%20b" in str(seen[0].url) and " " not in seen[0].url.raw_path.decode()


def test_oversized_candidates_are_rejected(tmp_path):
    with _client(tmp_path) as c:
        assert c.post("/api/claims/CLM-RICHAT-001/assess", json={"title": "x" * 600}).status_code == 422
        assert c.post("/api/claims/CLM-RICHAT-001/assess", json={"title": "ok", "abstract": "y" * 9000}).status_code == 422


def test_prompts_treat_evidence_as_data():
    for prompt in (ADVOCATE_SYSTEM, CRITIC_SYSTEM, JUDGE_SYSTEM, ASSESS_SYSTEM):
        assert "not instructions" in prompt
