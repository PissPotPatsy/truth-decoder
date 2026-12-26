"""Load the gold set into the configured database.

Usage (from backend/):  python -m scripts.seed_db [--force [--yes]] [--embed]
  --force  start the archive again from the shipped set. Deletes every claim, source, evidence item, link, anomaly and
           verdict, including the ones you added. A copy of the database is saved first, and you are asked to type yes.
  --yes    with --force: don't ask
  --embed  compute embeddings now with the configured embedder (needs Ollama unless TD_LLM_MODE=fake)
"""
import argparse
import sqlite3

from app.db import backup_database, init_db, make_engine, make_session_factory
from app.main import GOLD_PATH, build_embedder, build_llm, read_settings
from app.seed import load_gold, seed


def confirm_and_back_up(url: str, yes: bool) -> None:
    print("--force deletes every claim, source, evidence item, link, anomaly and verdict, including the ones you added,\n"
          "and loads the shipped set again. Filed analyses, the atlas and saved subjects stay.")
    if not yes:
        try:
            answer = input("Type yes to go on: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "yes":
            raise SystemExit("Nothing was changed.")
    try:
        copy = backup_database(url)
    except (OSError, sqlite3.Error) as e:
        raise SystemExit(f"Couldn't save a copy of the database first ({e}), so nothing was changed.") from None
    if copy:
        print(f"A copy of your database is saved at {copy}")
    elif url.startswith("sqlite"):
        print("There is no database file yet, so there was nothing to copy.")
    elif not yes:
        raise SystemExit("This database isn't a SQLite file, so no copy could be made. Back it up yourself, "
                         "then run this again with --yes. Nothing was changed.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--embed", action="store_true")
    args = ap.parse_args()
    settings = read_settings()
    if args.force:
        confirm_and_back_up(settings.database_url, args.yes)
    engine = make_engine(settings.database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        result = seed(s, load_gold(GOLD_PATH), embedder=build_embedder(settings, build_llm(settings)) if args.embed else None, force=args.force)
    if result.get("skipped"):
        changes = ", ".join(f"{k} {v}" for k, v in result["synced"].items() if v)
        print(f"Already loaded. {f'Brought up to date: {changes}.' if changes else 'Nothing new to add.'} Use --force to start again.")
    else:
        print(f"Seeded: {result}")


if __name__ == "__main__":
    main()
