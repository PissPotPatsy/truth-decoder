"""Load the gold set into the configured database.

Usage (from backend/):  python -m scripts.seed_db [--force] [--embed]
  --force  wipe and reload (deletes all verdicts, including your own runs)
  --embed  compute embeddings now with the configured embedder (needs Ollama unless TD_LLM_MODE=fake)
"""
import argparse

from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.main import GOLD_PATH, build_embedder, build_llm
from app.seed import load_gold, seed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--embed", action="store_true")
    args = ap.parse_args()
    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        result = seed(s, load_gold(GOLD_PATH), embedder=build_embedder(settings, build_llm(settings)) if args.embed else None, force=args.force)
    print("Already seeded; use --force to reload." if result.get("skipped") else f"Seeded: {result}")


if __name__ == "__main__":
    main()
