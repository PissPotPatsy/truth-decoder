"""Loop 4: a jury of judges from different model families."""
import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import FakeLLM, read_payload
from app.pipeline.adjudicate import adjudicate
from app.pipeline.jury import aggregate
from app.providers import ModelRouter, default_config, validate_config


class FakeJuryLLM(FakeLLM):
    def __init__(self, grades):
        super().__init__()
        self.grades = grades
        self.names = [f"fake:juror{i}" for i in range(len(grades))]

    def jurors(self):
        return self.names

    def json_as(self, juror, system, user):
        grade = self.grades[self.names.index(juror)]
        if grade is None:
            return {"grade": "nonsense"}
        ev = read_payload(user)["evidence"][0]["id"]
        return {"grade": grade, "rationale": [{"sentence": f"{juror} weighed the evidence.", "cites": [ev]}],
                "would_change_if": "More data.", "open_questions": [f"Question from {juror}"], "confidence_adjustment": 0.05}


def test_aggregate_is_conservative_and_measures_agreement():
    r = aggregate([("a", {"grade": "established"}), ("b", {"grade": "contradicted"}), ("c", {"grade": "speculative"})])
    assert r["grade"] == "speculative" and round(r["agreement"], 2) == 0.33
    r = aggregate([("a", {"grade": "contradicted"}), ("b", {"grade": "contradicted"}), ("c", {"grade": "unsupported"})])
    assert r["grade"] == "contradicted" and round(r["agreement"], 2) == 0.67
    r = aggregate([("a", {"grade": "established"}), ("b", {"grade": "unsupported"})])
    assert r["grade"] == "unsupported"  # even split falls to the weaker side


def test_jury_verdict_records_each_vote(session, embedder, settings):
    v = adjudicate(session, "CLM-RICHAT-001", FakeJuryLLM(["contradicted", "contradicted", "unsupported"]), embedder, settings)
    assert v["grade"] == "contradicted" and len(v["jury"]) == 3 and v["judged_by"].startswith("jury:")
    assert not any("disagreed" in n for n in v["notes"])


def test_split_jury_goes_to_review(session, embedder, settings):
    v = adjudicate(session, "CLM-RICHAT-001", FakeJuryLLM(["established", "contradicted", "speculative"]), embedder, settings)
    assert v["needs_review"] is True and any("disagreed" in n for n in v["notes"])


def test_unusable_jurors_fall_back_to_the_single_judge(session, embedder, settings):
    v = adjudicate(session, "CLM-RICHAT-001", FakeJuryLLM([None, None, "contradicted"]), embedder, settings)
    assert not v["judged_by"].startswith("jury:") and any("jury" in n.lower() for n in v["notes"])


def test_router_jurors_and_validation():
    s = Settings.from_env(overrides={"llm_mode": "live"})
    cfg = default_config(s)
    assert cfg["jury"]["enabled"] is False and len(cfg["jury"]["jurors"]) == 3
    cfg["jury"]["enabled"] = True
    seen = []
    r = ModelRouter(s, cfg, http=httpx.Client(transport=httpx.MockTransport(
        lambda req: seen.append(str(req.url)) or httpx.Response(200, json={"message": {"content": '{"grade": "unsupported"}'}}))))
    assert r.jurors() == ["anthropic:claude-opus-5-5", "openai:gpt-6-sol", "gemini:gemini-3.8-flash"]
    cfg["jury"]["jurors"] = [{"provider": "ollama", "model": "qwen2.5:14b"}]
    assert any("jury" in e for e in validate_config(cfg))
    cfg["jury"]["jurors"] = [{"provider": "ollama", "model": "qwen2.5:14b"}, {"provider": "ollama", "model": "gemma3:12b"}]
    assert validate_config(cfg) == [] and r.json_as("ollama:qwen2.5:14b", "S", "U") == {"grade": "unsupported"}
    assert seen[-1].endswith("/api/chat")


def test_models_api_toggles_the_jury(tmp_path):
    from app.main import create_app

    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "live",
                                     "model_config_path": str(tmp_path / "m.json")})
    with TestClient(create_app(settings=s)) as c:
        r = c.put("/api/models", json={"jury": {"enabled": True}}).json()
        assert r["jury"]["enabled"] is True and c.get("/api/health").json()["jury"] == 3
        bad = c.put("/api/models", json={"jury": {"enabled": True, "jurors": [{"provider": "nope", "model": "x"}]}})
        assert bad.status_code == 422
