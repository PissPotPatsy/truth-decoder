"""Model providers: local Ollama, Claude (Anthropic), GPT (OpenAI) and Gemini (Google).

Each pipeline role (extract, advocate, critic, judge) can use a different provider and model.
The line-up is saved to model_config.json and can be changed at runtime from the Models screen.
API keys are read from the environment (backend/.env) at call time and never stored elsewhere.
"""
import copy
import json
import os
import re
import time
from pathlib import Path

import httpx

from app.llm import LLMStopped, LLMUnavailable, parse_json

ROLES = ("extract", "advocate", "critic", "judge")
ROLE_ALIASES = {"scout": "extract", "assess": "judge"}  # helper tasks reuse a configured role

PROVIDERS = {
    "ollama": {"label": "Local (Ollama)", "key_env": None, "embeds": True},
    "anthropic": {"label": "Claude", "key_env": "ANTHROPIC_API_KEY", "embeds": False},
    "openai": {"label": "GPT", "key_env": "OPENAI_API_KEY", "embeds": True},
    "gemini": {"label": "Gemini", "key_env": "GEMINI_API_KEY", "embeds": True},
}
KEY_FALLBACKS = {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY")}

PRESETS = {
    "mixed": {
        "label": "Claude, GPT and Gemini together",
        "description": "Advocate on GPT, critic on Gemini, judge on Claude. With three vendors, "
                       "their blind spots are least likely to line up. Needs all three keys.",
        "roles": {"extract": ("anthropic", "claude-haiku-5-5"), "advocate": ("openai", "gpt-6-sol"),
                  "critic": ("gemini", "gemini-3.8-flash"), "judge": ("anthropic", "claude-opus-5-5")},
        "embed": ("openai", "text-embedding-3-small"),
    },
    "claude": {
        "label": "Claude only",
        "description": "Haiku splits claims, Sonnet argues both sides, Opus judges. "
                       "Embeddings stay on your current provider, since Anthropic has no embedding API.",
        "roles": {"extract": ("anthropic", "claude-haiku-5-5"), "advocate": ("anthropic", "claude-sonnet-5-5"),
                  "critic": ("anthropic", "claude-sonnet-5-5"), "judge": ("anthropic", "claude-opus-5-5")},
        "embed": None,
    },
    "gpt": {
        "label": "GPT only",
        "description": "GPT-6 Luna splits claims; GPT-6 Sol argues and judges.",
        "roles": {"extract": ("openai", "gpt-6-luna"), "advocate": ("openai", "gpt-6-sol"),
                  "critic": ("openai", "gpt-6-sol"), "judge": ("openai", "gpt-6-sol")},
        "embed": ("openai", "text-embedding-3-small"),
    },
    "gemini": {
        "label": "Gemini only",
        "description": "Gemini 3.5 Flash-Lite splits claims; Gemini 3.8 Flash argues and judges.",
        "roles": {"extract": ("gemini", "gemini-3.5-flash-lite"), "advocate": ("gemini", "gemini-3.8-flash"),
                  "critic": ("gemini", "gemini-3.8-flash"), "judge": ("gemini", "gemini-3.8-flash")},
        "embed": ("gemini", "gemini-embedding-001"),
    },
    "local": {
        "label": "Local models",
        "description": "Runs on your machine through Ollama. Free and private, but slower and less capable.",
        "roles": {"extract": ("ollama", "qwen2.5:7b"), "advocate": ("ollama", "hermes3:8b"),
                  "critic": ("ollama", "gemma3:12b"), "judge": ("ollama", "qwen2.5:14b")},
        "embed": ("ollama", "nomic-embed-text"),
    },
}


# ---------- keys and config ----------

def api_key(provider: str) -> str | None:
    for name in KEY_FALLBACKS.get(provider, (PROVIDERS[provider]["key_env"],)):
        if name and os.environ.get(name):
            return os.environ[name]
    return None


def key_status() -> dict:
    return {p: (True if meta["key_env"] is None else bool(api_key(p))) for p, meta in PROVIDERS.items()}


DEFAULT_JURORS = [{"provider": "anthropic", "model": "claude-opus-5-5"}, {"provider": "openai", "model": "gpt-6-sol"},
                  {"provider": "gemini", "model": "gemini-3.8-flash"}]


def default_config(settings) -> dict:
    return {"roles": {r: {"provider": getattr(settings, f"provider_{r}"), "model": settings.model_for(r)} for r in ROLES},
            "embed": {"provider": settings.embed_provider, "model": settings.model_embed},
            "jury": {"enabled": False, "jurors": copy.deepcopy(DEFAULT_JURORS)}}


def validate_config(cfg: dict) -> list[str]:
    errors = []
    roles = cfg.get("roles") or {}
    for r in ROLES:
        entry = roles.get(r) or {}
        if entry.get("provider") not in PROVIDERS:
            errors.append(f"{r}: unknown provider '{entry.get('provider')}'")
        if not str(entry.get("model", "")).strip():
            errors.append(f"{r}: model name is empty")
    embed = cfg.get("embed") or {}
    if embed.get("provider") not in PROVIDERS or not PROVIDERS[embed["provider"]]["embeds"]:
        errors.append(f"embedding: '{embed.get('provider')}' can't produce embeddings; use ollama, openai or gemini")
    if not str(embed.get("model", "")).strip():
        errors.append("embedding: model name is empty")
    jury = cfg.get("jury") or {}
    jurors = jury.get("jurors") or []
    for i, j in enumerate(jurors, 1):
        if j.get("provider") not in PROVIDERS or not str(j.get("model", "")).strip():
            errors.append(f"jury: juror {i} needs a known provider and a model name")
    if jury.get("enabled") and len(jurors) < 2:
        errors.append("jury: a jury needs at least two jurors")
    return errors


def apply_preset(cfg: dict, name: str) -> dict:
    preset = PRESETS[name]
    out = copy.deepcopy(cfg)
    out["roles"] = {r: {"provider": p, "model": m} for r, (p, m) in preset["roles"].items()}
    if preset["embed"]:
        out["embed"] = {"provider": preset["embed"][0], "model": preset["embed"][1]}
    return out


def merge_config(cfg: dict, update: dict) -> dict:
    out = copy.deepcopy(cfg)
    for r, entry in (update.get("roles") or {}).items():
        out["roles"][r] = {"provider": str(entry.get("provider", "")).strip(), "model": str(entry.get("model", "")).strip()}
    if update.get("embed"):
        out["embed"] = {"provider": str(update["embed"].get("provider", "")).strip(),
                        "model": str(update["embed"].get("model", "")).strip()}
    if isinstance(update.get("jury"), dict):
        jury = out.setdefault("jury", {"enabled": False, "jurors": copy.deepcopy(DEFAULT_JURORS)})
        if "enabled" in update["jury"]:
            jury["enabled"] = bool(update["jury"]["enabled"])
        if isinstance(update["jury"].get("jurors"), list):
            jury["jurors"] = [{"provider": str(j.get("provider", "")).strip(), "model": str(j.get("model", "")).strip()}
                              for j in update["jury"]["jurors"] if isinstance(j, dict) and str(j.get("model", "")).strip()]
    return out


def family(provider: str, model: str) -> str:
    if provider == "ollama":
        m = re.match(r"[a-z]+", model.lower())
        return f"ollama:{m.group(0) if m else model}"
    return provider


def warnings(cfg: dict) -> list[str]:
    out = []
    keys = key_status()
    used = {e["provider"] for e in cfg["roles"].values()} | {cfg["embed"]["provider"]}
    for p in sorted(used):
        if not keys.get(p, True):
            out.append(f"{PROVIDERS[p]['label']} has no API key. Add {PROVIDERS[p]['key_env']} to backend/.env.")
    jury = cfg.get("jury") or {}
    if jury.get("enabled"):
        for j in jury.get("jurors") or []:
            if not keys.get(j["provider"], True) and j["provider"] not in used:
                out.append(f"Juror {PROVIDERS[j['provider']]['label']} has no API key. Add {PROVIDERS[j['provider']]['key_env']} to backend/.env.")
        fams = [family(j["provider"], j["model"]) for j in jury.get("jurors") or []]
        if len(set(fams)) < len(fams):
            out.append("Some jurors share a model family, which weakens the point of a jury.")
    a, c = cfg["roles"]["advocate"], cfg["roles"]["critic"]
    if family(a["provider"], a["model"]) == family(c["provider"], c["model"]):
        out.append("The advocate and critic are in the same model family, so they are more likely to share blind spots.")
    return out


def load_config(path: Path, settings) -> dict:
    cfg = default_config(settings)
    if path and Path(path).exists():
        try:
            saved = json.loads(Path(path).read_text(encoding="utf-8"))
            merged = merge_config(cfg, saved)
            if not validate_config(merged):
                cfg = merged
        except (ValueError, OSError, AttributeError, TypeError):  # damaged, or not text
            pass
    return cfg


def save_config(path: Path, cfg: dict) -> None:
    Path(path).write_text(json.dumps(cfg, indent=2), encoding="utf-8")


# ---------- HTTP clients ----------

RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}  # passing faults, by each vendor's own advice
MAX_RETRIES, MAX_WAIT = 2, 20.0


class _Client:
    provider = ""

    def __init__(self, settings, http: httpx.Client | None = None):
        self.settings = settings
        self.http = http or httpx.Client(timeout=settings.llm_timeout)
        self.sleep = time.sleep

    @property
    def label(self):
        return PROVIDERS[self.provider]["label"]

    def _key(self) -> str:
        key = api_key(self.provider)
        if not key:
            raise LLMUnavailable(f"{self.label} needs an API key. Add {PROVIDERS[self.provider]['key_env']} to backend/.env, "
                                 "then open Models to pick it up.")
        return key

    @staticmethod
    def _wait(r, attempt) -> float | None:
        """Seconds to wait before asking again; None if the service wants longer than is worth waiting."""
        try:
            asked = float(r.headers.get("retry-after", ""))
        except ValueError:
            asked = 0.0
        if asked > MAX_WAIT:
            return None
        return asked if asked > 0 else float(2 ** attempt)

    def _send(self, url, model, **kwargs):
        try:
            return self.http.post(url, **kwargs)
        except httpx.ConnectError as exc:
            raise LLMUnavailable(self._unreachable()) from exc
        except httpx.TimeoutException as exc:
            raise LLMUnavailable(f"{self.label} ({model}) took longer than {self.settings.llm_timeout:.0f}s. "
                                 "Raise TD_LLM_TIMEOUT or pick a faster model.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"The connection to {self.label} dropped before it answered. Try again.") from exc

    def _post(self, url, model, **kwargs) -> dict:
        for attempt in range(MAX_RETRIES + 1):
            r = self._send(url, model, **kwargs)
            wait = self._wait(r, attempt) if r.status_code in RETRY_STATUS and attempt < MAX_RETRIES else None
            if wait is None:
                break
            self.sleep(wait)
        if r.status_code in (401, 403):
            raise LLMUnavailable(f"{self.label} rejected the API key ({r.status_code}). Check {PROVIDERS[self.provider]['key_env']} in backend/.env.")
        if r.status_code == 404:
            raise LLMUnavailable(f"{self.label} doesn't recognise the model '{model}'. Check the model name in Models.")
        if r.status_code == 429:
            raise LLMUnavailable(f"{self.label} is rate-limiting requests or the account is out of credit. Wait a minute and try again.")
        if r.status_code >= 400:
            raise LLMUnavailable(f"{self.label} returned an error ({r.status_code}): {r.text[:300]}")
        try:
            data = r.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise LLMUnavailable(f"{self.label} sent back a page instead of an answer. Try again shortly.")
        return data

    def _out_of_room(self, model):
        return LLMStopped(f"{self.label} ({model}) ran out of room before it finished its answer. "
                          "Raise TD_MAX_OUTPUT_TOKENS in backend/.env, or pick another model in Models.")

    def _declined(self, model, why=""):
        return LLMStopped(f"{self.label} ({model}) declined to answer{f' ({why})' if why else ''}. Try another model in Models.")

    def _unreachable(self):
        return f"Can't reach {self.label}. Check your internet connection."


class OllamaClient(_Client):
    provider = "ollama"

    def _unreachable(self):
        return f"Ollama isn't reachable at {self.settings.ollama_url}. Start Ollama, or switch to a cloud line-up in Models."

    def _out_of_room(self, model):
        return LLMStopped(f"{self.label} ({model}) ran out of room before it finished its answer. "
                          "Raise TD_OLLAMA_NUM_CTX in backend/.env, or pick another model in Models.")

    def _context(self, system, user) -> int:
        """Ollama gives 4,096 tokens on most computers unless asked for more. Room for the prompt (about 3 characters a
        token) and the answer, in steps, so the model isn't reloaded for every small difference."""
        need, size = (len(system) + len(user)) // 3 + 4096, max(self.settings.ollama_num_ctx, 1024)
        while size < need:
            size *= 2
        return size

    def chat_json(self, model, system, user):
        data = self._post(f"{self.settings.ollama_url.rstrip('/')}/api/chat", model, json={
            "model": model, "stream": False, "format": "json",
            "options": {"temperature": 0.2, "num_ctx": self._context(system, user)},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        if data.get("done_reason") == "length":
            raise self._out_of_room(model)
        return parse_json((data.get("message") or {}).get("content") or "")


class AnthropicClient(_Client):
    provider = "anthropic"
    URL = "https://api.anthropic.com/v1/messages"

    def chat_json(self, model, system, user):
        data = self._post(self.URL, model, headers={"x-api-key": self._key(), "anthropic-version": "2023-06-01"}, json={
            "model": model, "max_tokens": self.settings.max_output_tokens,
            "system": system + "\n\nRespond with a single JSON object and nothing else.",
            "messages": [{"role": "user", "content": user}]})
        if data.get("stop_reason") in ("max_tokens", "model_context_window_exceeded"):
            raise self._out_of_room(model)
        if data.get("stop_reason") == "refusal":
            raise self._declined(model)
        text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
        return parse_json(text)


class OpenAIClient(_Client):
    provider = "openai"
    URL = "https://api.openai.com/v1/responses"

    def chat_json(self, model, system, user):
        data = self._post(self.URL, model, headers={"Authorization": f"Bearer {self._key()}"}, json={
            "model": model, "instructions": system, "input": user,
            "text": {"format": {"type": "json_object"}}, "max_output_tokens": self.settings.max_output_tokens})
        parts = [c for item in data.get("output") or [] if item.get("type") == "message" for c in item.get("content") or []]
        if data.get("status") == "incomplete":
            why = (data.get("incomplete_details") or {}).get("reason") or "no reason given"
            raise self._out_of_room(model) if why == "max_output_tokens" else self._declined(model, why)
        if any(c.get("type") == "refusal" for c in parts):
            raise self._declined(model)
        text = data.get("output_text") or "".join(c.get("text", "") for c in parts if c.get("type") == "output_text")
        return parse_json(text)


class GeminiClient(_Client):
    provider = "gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def chat_json(self, model, system, user):
        data = self._post(f"{self.BASE}/{model}:generateContent", model, headers={"x-goog-api-key": self._key()}, json={
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": self.settings.max_output_tokens}})
        candidates = data.get("candidates") or []
        if not candidates:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no reason given")
            raise LLMStopped(f"Gemini returned no answer ({reason}).")
        why = candidates[0].get("finishReason")
        if why == "MAX_TOKENS":
            raise self._out_of_room(model)
        if why in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"):
            raise self._declined(model, why)
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return parse_json("".join(p.get("text", "") for p in parts if not p.get("thought")))

    def embed(self, model, texts):
        data = self._post(f"{self.BASE}/{model}:batchEmbedContents", model, headers={"x-goog-api-key": self._key()}, json={
            "requests": [{"model": f"models/{model}", "content": {"parts": [{"text": t}]}} for t in texts]})
        return [e["values"] for e in data["embeddings"]]


def _ollama_embed(self, model, texts):
    data = self._post(f"{self.settings.ollama_url.rstrip('/')}/api/embed", model, json={"model": model, "input": texts})
    return data["embeddings"]


def _openai_embed(self, model, texts):
    data = self._post("https://api.openai.com/v1/embeddings", model, headers={"Authorization": f"Bearer {self._key()}"},
                      json={"model": model, "input": texts})
    return [d["embedding"] for d in sorted(data["data"], key=lambda d: d["index"])]


OllamaClient.embed = _ollama_embed
OpenAIClient.embed = _openai_embed
CLIENTS = {"ollama": OllamaClient, "anthropic": AnthropicClient, "openai": OpenAIClient, "gemini": GeminiClient}


# ---------- routing ----------

class ModelRouter:
    """Implements the llm interface (json, name_for) by sending each role to its configured provider."""

    def __init__(self, settings, config: dict, http: httpx.Client | None = None):
        self.settings = settings
        self.config = config
        self._http = http
        self._clients: dict = {}

    def client(self, provider: str):
        if provider not in self._clients:
            self._clients[provider] = CLIENTS[provider](self.settings, self._http)
        return self._clients[provider]

    def name_for(self, role: str) -> str:
        c = self.config["roles"][ROLE_ALIASES.get(role, role)]
        return f"{c['provider']}:{c['model']}"

    def json(self, role: str, system: str, user: str) -> dict:
        c = self.config["roles"][ROLE_ALIASES.get(role, role)]
        return self.client(c["provider"]).chat_json(c["model"], system, user)

    def jurors(self) -> list[str]:
        jury = self.config.get("jury") or {}
        return [f"{j['provider']}:{j['model']}" for j in jury.get("jurors") or []] if jury.get("enabled") else []

    def json_as(self, juror: str, system: str, user: str) -> dict:
        provider, model = juror.split(":", 1)
        return self.client(provider).chat_json(model, system, user)


class RoutedEmbedder:
    """Embeds with whichever provider the router's config names. The name changes with the config,
    which makes stored vectors from another model stale and triggers re-embedding."""

    def __init__(self, router: ModelRouter):
        self.router = router

    @property
    def name(self) -> str:
        e = self.router.config["embed"]
        return f"{e['provider']}:{e['model']}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        e = self.router.config["embed"]
        return self.router.client(e["provider"]).embed(e["model"], texts)
