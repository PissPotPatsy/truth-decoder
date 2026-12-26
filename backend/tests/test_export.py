"""Loop 6: Markdown dossiers."""
from fastapi.testclient import TestClient

from app.config import Settings
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app


def _client(tmp_path):
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    return TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder()))


def test_single_dossier(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/api/claims/CLM-YDIH-001/dossier.md")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
        md = r.text
        assert md.startswith("# A cosmic impact or airburst triggered the Younger Dryas cooling")
        assert "**Verdict:** Contested" in md and "## Evidence against" in md
        assert "https://doi.org/10.1016/j.earscirev.2023.104502" in md
        assert "[2]" in md and "## References" in md
        # Every source on this claim is now checked; the Sphinx claim still cites one that isn't.
        assert "Detail to verify" in c.get("/api/claims/CLM-SPHINX-001/dossier.md").text


def test_archive_dossier(tmp_path):
    with _client(tmp_path) as c:
        md = c.get("/api/export/dossiers.md").text
        assert md.count("\n# ") + md.startswith("# ") >= 28 and "Truth-Decoder archive" in md
