"""Check every stored source against OpenAlex (DOI, title, year, retraction).

Usage (from backend/):  python -m scripts.verify_sources [--flagged-only]
Set OPENALEX_API_KEY in backend/.env first; the free keyless allowance runs out quickly.
"""
import argparse

from dotenv import load_dotenv

from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.main import BACKEND_DIR
from app.scholarly import Scholarly
from app.verify import verify_sources


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flagged-only", action="store_true", help="only sources marked 'Detail to verify'")
    args = ap.parse_args()
    load_dotenv(BACKEND_DIR / ".env")
    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        report = verify_sources(s, Scholarly(settings), only_flagged=args.flagged_only)
    for item in report["items"]:
        print(f"{item['result']:<10} {item['source_id']:<28} {item['note']}")
    print({k: v for k, v in report.items() if k != "items"})


if __name__ == "__main__":
    main()
