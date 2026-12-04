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
    max_output_tokens: int = 8000
    model_config_path: str = ""
    match_threshold: float = 0.82
    k_per_layer: int = 3
    retrieval_min_score: float = 0.35
    review_threshold: float = 0.6
    autoseed: bool = True
    contact_email: str = ""  # sent to OpenAlex's polite pool when set
    sites_seed: str = "full"  # site gazetteer on first start: "full" (researched list + Wikidata + OSM), "curated", or "none"
    sites_refresh_days: int = 7  # re-import Wikidata and OpenStreetMap this often, in the background; 0 turns it off
    sites_sources: str = "wikidata,osm,wikidata_objects"
    subjects_check_days: int = 7  # re-check watched subjects for new papers, books and records this often; 0 turns it off
    # Origins allowed to make read-only (GET) requests, such as a Tauri app rendering /api/graph.json.
    cors_origins: str = "tauri://localhost,http://tauri.localhost,https://tauri.localhost,http://localhost:1420"

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Settings":
        values = {}
        for f in fields(cls):
            raw = os.environ.get(f"TD_{f.name.upper()}")
            if raw is None:
                continue
            if f.type in ("bool", bool):
                values[f.name] = _bool(raw)
            elif f.type in ("int", int):
                values[f.name] = int(raw)
            elif f.type in ("float", float):
                values[f.name] = float(raw)
            else:
                values[f.name] = raw
        if values.get("llm_mode") == "ollama":  # older .env files
            values["llm_mode"] = "live"
        return replace(cls(**values), **(overrides or {}))

    def model_for(self, role: str) -> str:
        return getattr(self, f"model_{role}")
