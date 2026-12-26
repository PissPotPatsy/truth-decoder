"""Runtime settings, read from environment variables (and backend/.env if present)."""
import os
from dataclasses import dataclass, fields, replace


def _bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./truth_decoder.db"
    llm_mode: str = "live"  # "live" for real models (local or cloud), "fake" for offline tests
    ollama_url: str = "http://127.0.0.1:11434"
    # Starting line-up. After the first run, the Models screen saves choices to model_config.json.
    provider_extract: str = "ollama"
    provider_advocate: str = "ollama"
    provider_critic: str = "ollama"
    provider_judge: str = "ollama"
    embed_provider: str = "ollama"
    model_extract: str = "qwen2.5:7b"
    model_advocate: str = "hermes3:8b"
    model_critic: str = "gemma3:12b"
    model_judge: str = "qwen2.5:14b"
    model_embed: str = "nomic-embed-text"
    llm_timeout: float = 300.0
    max_output_tokens: int = 25000  # for cloud models; reasoning counts towards it, and OpenAI advises at least 25,000
    ollama_num_ctx: int = 8192  # context window asked of local models; grows by itself for a longer prompt
    model_config_path: str = ""
    match_threshold: float = 0.82
    k_per_layer: int = 3
    retrieval_min_score: float = 0.35  # a minimum for every embedder; pipeline/retrieve.py asks more where 0.35 says nothing
    review_threshold: float = 0.6
    autoseed: bool = True
    contact_email: str = ""  # sent only to Crossref when set
    sites_seed: str = "full"  # site gazetteer on first start: "full" (researched list + Wikidata + OSM), "curated", or "none"
    sites_refresh_days: int = 7  # re-import Wikidata and OpenStreetMap this often, in the background; 0 turns it off
    sites_sources: str = "wikidata,osm,wikidata_objects"
    subjects_check_days: int = 7  # re-check watched subjects for new papers, books and records this often; 0 turns it off
    # Origins allowed to make read-only (GET) requests, such as a Tauri app rendering /api/graph.json.
    cors_origins: str = "tauri://localhost,http://tauri.localhost,https://tauri.localhost,http://localhost:1420"
    # Extra names or addresses the app answers to, comma-separated (such as a Tailscale name). This computer always works.
    allowed_hosts: str = ""

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Settings":
        values = {}
        for f in fields(cls):
            raw = os.environ.get(f"TD_{f.name.upper()}")
            if raw is None:
                continue
            if f.type in ("bool", bool):
                values[f.name] = _bool(raw)
            elif f.type in ("int", int, "float", float):
                whole = f.type in ("int", int)
                if not raw.strip():
                    continue  # left blank: use the default
                try:
                    values[f.name] = int(raw) if whole else float(raw)
                except ValueError:
                    raise ValueError(f"TD_{f.name.upper()} should be a {'whole ' if whole else ''}number, not '{raw}'.") from None
            else:
                values[f.name] = raw
        if values.get("llm_mode") == "ollama":  # older .env files
            values["llm_mode"] = "live"
        return replace(cls(**values), **(overrides or {}))

    def model_for(self, role: str) -> str:
        return getattr(self, f"model_{role}")
