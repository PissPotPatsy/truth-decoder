"""Provider clients: request shape, response parsing and error messages, with no network calls."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import LLMResponseError, LLMUnavailable
from app.providers import (PRESETS, PROVIDERS, ROLES, ModelRouter, RoutedEmbedder, apply_preset,
                           default_config, validate_config, warnings)


def _router(handler, config=None, settings=None):
    settings = settings or Settings.from_env(overrides={"llm_mode": "live"})
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return ModelRouter(settings, config or default_config(settings), http=http)


def _one_role(provider, model):
    cfg = default_config(Settings.from_env(overrides={"llm_mode": "live"}))
    cfg["roles"]["judge"] = {"provider": provider, "model": model}
    return cfg


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-oai-test")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test")


def test_anthropic_request_and_parse():
    seen = {}

    def handler(req):
        seen["url"], seen["headers"], seen["body"] = str(req.url), req.headers, json.loads(req.content)
        return httpx.Response(200, json={"content": [{"type": "text", "text": '{"grade": "contradicted"}'}], "stop_reason": "end_turn"})

    out = _router(handler, _one_role("anthropic", "claude-opus-5-5")).json("judge", "SYS", "USER")
    assert out == {"grade": "contradicted"}
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == "sk-ant-test" and seen["headers"]["anthropic-version"]
    assert seen["body"]["model"] == "claude-opus-5-5" and seen["body"]["system"].startswith("SYS")
    assert seen["body"]["messages"] == [{"role": "user", "content": "USER"}]


def test_openai_request_and_parse():
    seen = {}

    def handler(req):
        seen["url"], seen["headers"], seen["body"] = str(req.url), req.headers, json.loads(req.content)
        return httpx.Response(200, json={"output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "content": [{"type": "output_text", "text": '{"grade": "unsupported"}'}]}]})

    out = _router(handler, _one_role("openai", "gpt-6-sol")).json("judge", "SYS", "USER")
    assert out == {"grade": "unsupported"}
    assert seen["url"] == "https://api.openai.com/v1/responses"
    assert seen["headers"]["authorization"] == "Bearer sk-oai-test"
    assert seen["body"]["instructions"] == "SYS" and seen["body"]["input"] == "USER"
    assert seen["body"]["text"]["format"]["type"] == "json_object"


def test_gemini_request_and_parse_skips_thoughts():
    seen = {}

    def handler(req):
        seen["url"], seen["headers"], seen["body"] = str(req.url), req.headers, json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [
            {"text": "thinking...", "thought": True}, {"text": '{"grade": "speculative"}'}]}}]})

    out = _router(handler, _one_role("gemini", "gemini-3.8-flash")).json("judge", "SYS", "USER")
    assert out == {"grade": "speculative"}
    assert seen["url"].endswith("/v1beta/models/gemini-3.8-flash:generateContent")
    assert seen["headers"]["x-goog-api-key"] == "gm-test"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "SYS"


def test_gemini_blocked_prompt_is_a_response_error():
    r = _router(lambda req: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
                _one_role("gemini", "gemini-3.8-flash"))
    with pytest.raises(LLMResponseError, match="SAFETY"):
        r.json("judge", "SYS", "USER")


def test_missing_key_names_the_variable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    r = _router(lambda req: httpx.Response(200), _one_role("openai", "gpt-6-sol"))
    with pytest.raises(LLMUnavailable, match="OPENAI_API_KEY"):
        r.json("judge", "SYS", "USER")


@pytest.mark.parametrize("status,needle", [(401, "API key"), (404, "model"), (429, "rate")])
def test_http_errors_are_explained(status, needle):
    r = _router(lambda req: httpx.Response(status, json={"error": {"message": "x"}}), _one_role("anthropic", "claude-opus-5-5"))
    with pytest.raises(LLMUnavailable, match=needle):
        r.json("judge", "SYS", "USER")


def test_embedders_parse_each_provider():
    def handler(req):
        if "openai" in str(req.url):
            return httpx.Response(200, json={"data": [{"index": 1, "embedding": [0.0, 1.0]}, {"index": 0, "embedding": [1.0, 0.0]}]})
        return httpx.Response(200, json={"embeddings": [{"values": [1.0, 0.0]}, {"values": [0.0, 1.0]}]})

    for provider, model in (("openai", "text-embedding-3-small"), ("gemini", "gemini-embedding-001")):
        cfg = default_config(Settings.from_env(overrides={"llm_mode": "live"}))
        cfg["embed"] = {"provider": provider, "model": model}
        emb = RoutedEmbedder(_router(handler, cfg))
        assert emb.embed(["a", "b"]) == [[1.0, 0.0], [0.0, 1.0]]
        assert emb.name == f"{provider}:{model}"


def test_presets_are_valid():
    base = default_config(Settings.from_env(overrides={"llm_mode": "live"}))
    for name in PRESETS:
        cfg = apply_preset(base, name)
        assert validate_config(cfg) == [], name
        assert set(cfg["roles"]) == set(ROLES)


def test_validation_rejects_bad_config():
    cfg = default_config(Settings.from_env(overrides={"llm_mode": "live"}))
    cfg["roles"]["judge"] = {"provider": "skynet", "model": "x"}
    cfg["embed"] = {"provider": "anthropic", "model": "none"}
    errs = validate_config(cfg)
    assert any("skynet" in e for e in errs) and any("embedding" in e for e in errs)


def test_warnings_flag_shared_family_and_missing_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    cfg = apply_preset(default_config(Settings.from_env(overrides={"llm_mode": "live"})), "gemini")
    w = " ".join(warnings(cfg))
    assert "GEMINI_API_KEY" in w and "same model family" in w
    assert not any("same model family" in x for x in warnings(apply_preset(cfg, "mixed")))


def test_models_api_switches_and_persists(tmp_path):
    from app.main import create_app

    settings = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "live",
                                            "model_config_path": str(tmp_path / "models.json")})
    with TestClient(create_app(settings=settings)) as c:
        r = c.put("/api/models", json={"preset": "mixed"}).json()
        assert r["roles"]["judge"]["provider"] == "anthropic"
        assert r["roles"]["advocate"]["provider"] == "openai"
        assert r["roles"]["critic"]["provider"] == "gemini"
        assert c.get("/api/health").json()["models"]["judge"].startswith("anthropic:")
        bad = c.put("/api/models", json={"roles": {"judge": {"provider": "nope", "model": "x"}}})
        assert bad.status_code == 422
    with TestClient(create_app(settings=settings)) as c:  # survives a restart
        assert c.get("/api/models").json()["roles"]["critic"]["provider"] == "gemini"


def test_models_api_is_read_only_offline(tmp_path):
    from app.embed import HashEmbedder
    from app.llm import FakeLLM
    from app.main import create_app

    settings = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    with TestClient(create_app(settings=settings, llm=FakeLLM(), embedder=HashEmbedder())) as c:
        assert c.get("/api/models").json()["editable"] is False
        assert c.put("/api/models", json={"preset": "mixed"}).status_code == 409
