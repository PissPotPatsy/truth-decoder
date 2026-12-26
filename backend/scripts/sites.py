"""Site gazetteer from the command line.

  python -m scripts.sites stats
  python -m scripts.sites refresh wikidata                         re-import megalithic sites from Wikidata now
  python -m scripts.sites refresh osm                              ... from OpenStreetMap (all megalith tags, worldwide)
  python -m scripts.sites refresh wikidata --scope archaeological --country Q142     every archaeological site in France
  python -m scripts.sites refresh osm --scope archaeological --bbox 47 -5 49 -1      every archaeological site in an area
  python -m scripts.sites import-file survey.csv                   CSV, GeoJSON, KML or JSON
  python -m scripts.sites export sites.csv [--curated]
  python -m scripts.sites search stonehenge

Uses the same database as the app (TD_DATABASE_URL, from the environment or backend/.env, default ./truth_decoder.db).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import site_sources as src  # noqa: E402
from app import sites  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import init_db, make_engine, make_session_factory  # noqa: E402

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats")
    r = sub.add_parser("refresh")
    r.add_argument("source", choices=["wikidata", "osm"])
    r.add_argument("--scope", choices=["megalithic", "archaeological"], default="megalithic")
    r.add_argument("--country", help="Wikidata country id, such as Q142")
    r.add_argument("--bbox", nargs=4, type=float, metavar=("SOUTH", "WEST", "NORTH", "EAST"))
    f = sub.add_parser("import-file")
    f.add_argument("path", type=Path)
    e = sub.add_parser("export")
    e.add_argument("path", type=Path)
    e.add_argument("--curated", action="store_true")
    q = sub.add_parser("search")
    q.add_argument("words", nargs="+")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # a Windows console or file may not hold every name otherwise
    load_dotenv(ENV_FILE)
    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        if not s.query(sites.Site).count():
            print("Loading the shipped site lists first.")
            sites.seed_sites(s, "full")
        sites.rebuild_search_text(s)
    if a.cmd == "stats":
        with Session() as s:
            fac = sites.facets(s)
            print(f"{fac['total']:,} sites; {fac['curated']} researched; {fac['oriented']} with an orientation")
            for k, n in list(fac["kinds"].items())[:15]:
                print(f"  {sites.KINDS.get(k, k):28} {n:,}")
            for r in sites.imports(s, 8):
                print(f"  {r['source']:32} {r['status']:7} {r['added']:>7,} new {r['updated']:>7,} updated  {(r['finished_at'] or '')[:16]}")
    elif a.cmd == "refresh":
        try:
            run = sites.refresh(Session, a.source, a.scope, a.country, a.bbox)
        except src.FetchError as err:
            sys.exit(str(err))
        print(json.dumps({k: run[k] for k in ("source", "scope", "records", "added", "updated", "error")}, indent=1))
    elif a.cmd == "import-file":
        records = src.parse_file(a.path.name, a.path.read_text(encoding="utf-8", errors="replace"))
        with Session() as s:
            run = sites.merge(s, records, source=f"file:{a.path.name}", scope="file", params={"filename": a.path.name}, origin="file")
        print(json.dumps({k: run[k] for k in ("records", "added", "updated", "error")}, indent=1))
    elif a.cmd == "export":
        with Session() as s, a.path.open("w", newline="", encoding="utf-8") as fh:
            rows = sites.export_rows(s, curated=True if a.curated else None)
            first = next(rows, None)
            if first:
                w = csv.DictWriter(fh, fieldnames=list(first))
                w.writeheader()
                w.writerow(first)
                n = 1
                for row in rows:
                    w.writerow(row)
                    n += 1
                print(f"{n:,} sites written to {a.path}")
    elif a.cmd == "search":
        with Session() as s:
            for x in sites.search(s, q=" ".join(a.words), limit=20)["sites"]:
                print(f"{x['site_id']:22} {x['name'][:50]:50} {x['kind_label']:18} {x['country'] or ''}")


if __name__ == "__main__":
    main()
