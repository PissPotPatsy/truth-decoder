"""Build the view-only copy of Truth-Decoder: plain files that open in any browser, with no server and nothing to install.

    python tools/build_web_view.py --out dist        # build, then compare 200 random questions with the app's own answers
    python tools/build_web_view.py --out dist --queries 0

It starts the app offline on a new, empty database (it never reads yours), asks it for everything the pages show, and writes
the pages, frontend/webview.js and the answers to --out, with a manifest beside that folder. Needs what the app needs, and
Node for the comparison. Nothing is published.

When the app gains an address (GET /api/...), the build stops and names it: add it to WHOLE (kept word for word), or to
ANSWERED (webview.js works it out from files) or LEFT_OUT, and run it again.
"""
from __future__ import annotations

import argparse
import datetime
import gzip
import http.client
import json
import math
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
TITLE = "Truth-Decoder"
SEARCH_WORDS = ("Truth-Decoder weighs claims about lost civilisations, ancient astronomy, psi and esoteric texts, and the mainstream answers to them, by the same rules. "
                "Read each claim with the evidence for and against, a ledger of anomalies, a library of published work, and an atlas of about {sites} ancient sites and objects on a map. "
                "Search it all, turn a 3D constellation of claims, see the ancient sky, and test number coincidences. This is a view-only copy in dark blue and gold or pale vellum.")

# Kept word for word. A pair is a list and the address of each thing in it: (list, key of the rows, key of the id).
WHOLE = {"/api/claims": (None, "claim_id"), "/api/anomalies": ("anomalies", "anomaly_id"), "/api/dashboard": None, "/api/lexicon": None, "/api/skills": None, "/api/models": None,
         "/api/graph.json": None, "/api/sites/facets": None, "/api/sky": None,
         # From the measurements release on.
         "/api/measurements": ("places", "id"), "/api/materials": ("items", "id"), "/api/erosion": None}
ANSWERED = {"/api/health", "/api/search", "/api/library", "/api/library/people", "/api/library/people/{person_id}", "/api/library/claims", "/api/sites", "/api/sites/points", "/api/sites/{site_id}",
            "/api/sites/{site_id}/orientation", "/api/sites/{site_id}/physical", "/api/sky/precession", "/api/subjects", "/api/subjects/find"}
LEFT_OUT = {"/api/claims/{claim_id}/brief.json", "/api/sources/{source_id}/citing", "/api/claims/{claim_id}/dossier.md", "/api/export/dossiers.md", "/api/graph/{claim_id}", "/api/analyses",
            "/api/analyses/{analysis_id}", "/api/subject/outside", "/api/subjects/{subject_id}", "/api/sites/imports", "/api/sites/leads", "/api/sites/export.csv", "/api/sites/export.geojson",
            "/api/sites/{site_id}/brief.json"}
PAGE_FILES = [".js", ".css"]
SHELVES = 48         # files the atlas records are spread over
SHELF_SIZE = 100_000  # bytes, about, for the files that hold claims, anomalies and other lists one by one
MAX_FILES, MAX_FILE, MAX_ALL = 255, 16 * 2**20, 64 * 2**20  # what the host takes
DEEP_DATES = (25_000, 30_000, 40_000, 50_000, 75_000, 100_000, 150_000, 200_000, 300_000, 500_000, 750_000, 1_000_000)  # years BC


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def lines(rows) -> str:
    """A JSON array with one record per line."""
    return "[\n" + ",\n".join(dumps(r) for r in rows) + "\n]\n"


def table(d: dict) -> str:
    """A JSON object whose long lists have one record per line."""
    return "{\n" + ",\n".join(f"{dumps(k)}:{lines(v).strip() if isinstance(v, list) and len(v) > 20 else dumps(v)}" for k, v in d.items()) + "\n}\n"


class App:
    """The app itself, offline, on a new database in a scratch folder."""

    def __init__(self, port: int | None):
        self.folder = tempfile.TemporaryDirectory(prefix="web-view-")
        self.db = Path(self.folder.name) / "td.db"
        if port is None:
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
        self.port, self.base, self.line = port, f"http://127.0.0.1:{port}", None
        # Only what the app needs to run: no keys, no settings and no contact address from this computer.
        env = {k: v for k, v in os.environ.items() if not k.startswith("TD_") and not k.endswith("_API_KEY")}
        env |= {"TD_DATABASE_URL": f"sqlite:///{self.db}", "TD_LLM_MODE": "fake", "TD_SITES_SEED": "full", "TD_SITES_REFRESH_DAYS": "0", "TD_SUBJECTS_CHECK_DAYS": "0", "TD_CONTACT_EMAIL": ""}
        self.log = open(Path(self.folder.name) / "server.log", "w+", encoding="utf-8")
        self.server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", str(port)], cwd=BACKEND, env=env,
                                       stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(600):
            if self.server.poll() is not None:
                break
            try:
                if not self.get("/api/sites/facets")["refresh"]["seeding"]:
                    return
            except OSError:
                pass
            time.sleep(0.5)
        self.log.seek(0)
        said = self.log.read()[-3000:]
        self.close()
        raise SystemExit(f"The app didn't start.\n{said}")

    def get(self, path: str):
        """One line kept open: the atlas alone takes 21,000 questions."""
        self.line = self.line or http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        try:
            self.line.request("GET", path)
            r = self.line.getresponse()
            body = r.read()
        except (OSError, http.client.HTTPException) as e:
            self.line = None
            raise OSError(str(e)) from None
        if r.status != 200:
            raise SystemExit(f"{path} answered {r.status}: {body[:200]!r}")
        return json.loads(body)

    def close(self):
        self.server.terminate()
        self.server.wait(20)
        self.log.close()
        self.folder.cleanup()


class Out:
    def __init__(self, folder: Path):
        if folder.exists() and any(folder.iterdir()) and not (folder / "webview.js").exists():
            raise SystemExit(f"{folder} holds something else; give an empty folder.")
        shutil.rmtree(folder, ignore_errors=True)
        (folder / "data").mkdir(parents=True)
        shutil.copy(FRONTEND / "webview.js", folder)  # first, so a build that was stopped can be run again
        self.folder = folder

    def data(self, name: str, text: str):
        path = self.folder / "data" / f"{name}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- what is kept whole
def check_addresses(app: App):
    known = set(WHOLE) | {f"{k}/" for k, v in WHOLE.items() if v} | ANSWERED | LEFT_OUT
    new = []
    for path, ways in app.get("/openapi.json")["paths"].items():
        if "get" in ways and path.startswith("/api/") and path not in known and re.sub(r"\{\w+\}$", "", path) not in known:
            new.append(path)
    if new:
        raise SystemExit("The app has addresses this tool doesn't know: " + ", ".join(new) + ". Add each to WHOLE, ANSWERED or LEFT_OUT.")


def shelf(name: str, of: int) -> int:
    """Which of `of` files holds this one. webview.js reckons the same."""
    h = 0
    for c in name:
        h = (h * 31 + ord(c)) % of
    return h


def whole(app: App, out: Out) -> dict:
    """What was kept: each name with the number of files its rows are spread over, or 0 when it has none."""
    has, kept = app.get("/openapi.json")["paths"], {}
    for path, each in WHOLE.items():
        if path not in has:
            continue
        reply, name = app.get(path), path.removeprefix("/api/").removesuffix(".json").replace("/", "-")
        if path == "/api/sites/facets":  # when and how this scratch database was filled is nobody's business
            reply |= {"imports": [], "refresh": {"every_days": 0, "sources": "", "running": None, "last_error": None, "seeding": False}}
        if path == "/api/models":
            reply = {"presets": {k: {"label": v["label"], "description": v["description"]} for k, v in reply["presets"].items()}, "preview": True, "editable": False}
        if path == "/api/dashboard":
            reply |= {"models": {}, "jury": []}
        out.data(name, lines(reply) if isinstance(reply, list) else table(reply))
        kept[name] = 0
        if each:
            rows, key = each
            ones = {row[key]: app.get(f"{path}/{urllib.parse.quote(row[key])}") for row in (reply if rows is None else reply[rows])}
            kept[name] = n = max(1, round(sum(len(dumps(x)) for x in ones.values()) / SHELF_SIZE))
            for i in range(n):
                out.data(f"{name}/{i}", table({k: v for k, v in ones.items() if shelf(k, n) == i}))
    return kept


# ---------------------------------------------------------------- the atlas
def every_site(app: App) -> list[dict]:
    """In the order the lists show them."""
    rows = []
    while True:
        r = app.get(f"/api/sites?limit=500&offset={len(rows)}")
        rows += r["sites"]
        if len(rows) >= r["total"]:
            return rows


USUAL = {"category": "site", "material": None, "held_at": None, "country": None, "megalithic": True, "status": "recorded", "curated": False, "lat": None, "lon": None, "date_from": None,
         "date_to": None, "alt_names": [], "periods": [], "heritage": [], "external_ids": {}, "mainstream_date": None, "alternative_dates": [], "orientation_list": [], "orientations": 0,
         "notes": "", "coords_from": "wikidata", "claim_ids": [], "anomaly_ids": [], "mainstream_reading": None, "alternative_readings": [], "found_at": None}  # as in webview.js
WORKED_OUT = {"unnamed", "readings", "kind_label", "kind_labels", "status_text", "category_label", "links", "origins", "first_seen", "updated_at", "created_by", "analyses", "pipeline", "alternatives"}


def slim_record(d: dict) -> dict:
    """What differs from the usual record. webview.js puts the rest back."""
    rec = {k: v for k, v in d.items() if k not in WORKED_OUT and not (k in USUAL and v == USUAL[k])}
    if d["unnamed"]:
        rec["name"] = ""
    if d["kinds"] == [d["kind"]]:
        rec.pop("kinds")
    qid = re.search(r"-(Q\d+)$", d["site_id"])
    seen = d["sources"][0]["first_seen"] if d["sources"] else None
    if qid and d["sources"] == [{"origin": "wikidata", "record": qid[1], "url": f"https://www.wikidata.org/wiki/{qid[1]}", "license": "CC0-1.0", "name": "", "first_seen": seen, "last_seen": seen}]:
        rec.pop("sources")
        rec["seen"] = seen
    ext = dict(d["external_ids"])
    if qid and ext.get("wikidata") == qid[1]:
        ext.pop("wikidata")
        rec.pop("external_ids", None)
        if ext:
            rec["external_ids"] = ext
    return rec


def atlas(app: App, out: Out, summaries: list[dict]) -> list[dict]:
    countries, kinds, rows, details = [], [], [], []
    shelves: list[list] = [[] for _ in range(SHELVES)]

    def at(words, w):
        if w not in words:
            words.append(w)
        return words.index(w)

    for s in summaries:
        d = app.get(f"/api/sites/{urllib.parse.quote(s['site_id'])}")
        if d["analyses"]:
            raise SystemExit("A new database now holds filed analyses; teach slim_record() and webview.js to carry them.")
        details.append(d)
        shelves[shelf(s["site_id"], SHELVES)].append(slim_record(d))
        obj = s["category"] == "object"
        rare = {"obj": 1 if obj else None, "status": s["status"] if s["status"] != "recorded" else None, "researched": 1 if s["curated"] else None, "megalithic": None if s["megalithic"] else False,
                "from": s["date_from"], "to": s["date_to"], "faces": s["orientations"] or None, "dates": s["alternatives"] or None, "readings": s["readings"] or None, "material": s["material"],
                "held": s["held_at"], "kinds": s["kinds"] if s["kinds"] != [s["kind"]] else None, "also": d["alt_names"] or None, "found": (d["found_at"] or {}).get("place") or None}
        rare = {k: v for k, v in rare.items() if v is not None}
        m = re.fullmatch(rf"{'OBJ' if obj else 'SITE'}-Q([1-9]\d*)", s["site_id"])
        row = [int(m[1]) if m else s["site_id"], "" if s["unnamed"] else s["name"], s["lat"], s["lon"], at(countries, s["country"]), at(kinds, s["kind"])]
        rows.append([*row, rare] if rare else row)
    head = {"fields": ["id", "name", "lat", "lon", "country", "kind", "what isn't usual"], "countries": countries, "kinds": kinds, "first_seen": min(s["first_seen"] for s in summaries)}
    out.data("atlas", lines([head, *rows]))
    for i, recs in enumerate(shelves):
        out.data(f"records/{i}", lines(recs))
    for d in details:
        if d["orientations"] and d["lat"] is not None:
            out.data(f"facing/{d['site_id']}", dumps({t: app.get(f"/api/sites/{d['site_id']}/orientation?tolerance={t}") for t in ("0.5", "1", "2")}) + "\n")
    return details


def physical(app: App, out: Out, details: list[dict]) -> dict:
    """From the measurements release on: what each record is made of. Most have nothing to say, so one empty answer stands for those."""
    if "/api/sites/{site_id}/physical" not in app.get("/openapi.json")["paths"]:
        return {}
    kept, none = {}, None
    for d in details:
        r = app.get(f"/api/sites/{urllib.parse.quote(d['site_id'])}/physical")
        if r["stones"] or r["measured"] or r["scans"] or d["curated"]:
            kept[d["site_id"]] = r
        else:
            none = none or r | {"rain_history": None}
    out.data("physical", table({"": none, **kept}))
    return {"physical": 0}


# ---------------------------------------------------------------- the library and the search
def search_words(app: App, out: Out, details: list[dict]):
    """The records behind each group of the search, in the order the app reads them: what to match, what to show, where it leads."""
    con = sqlite3.connect(app.db)
    con.row_factory = sqlite3.Row
    read = lambda sql: [{k: json.loads(v) if k in ("authors", "standard_explanations", "alternative_explanations") and v else v for k, v in dict(r).items()} for r in con.execute(sql)]  # noqa: E731
    for t in ("analysis", "subject"):
        if con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]:
            raise SystemExit(f"A new database now holds rows in '{t}'; teach search_words() and webview.js to carry them.")
    grade = {c["claim_id"]: None if (c["latest"] or {}).get("status") == "needs_review" else (c["latest"] or {}).get("grade") for c in app.get("/api/claims")}
    claims = [{"id": c["claim_id"], "title": c["text"], "text": c["text"], "route": f"#/claim/{c['claim_id']}",
               "meta": {"stance": c["stance"], "topic": c["topic"], "originator": c["originator"], "grade": grade[c["claim_id"]]},
               "match": [c["text"], c["originator"], c["origin_ref"], c["topic"], c["cluster"], c["claim_id"]]} for c in read("SELECT * FROM claim ORDER BY rowid")]
    told = lambda x: str(x.get("text") or x.get("summary") or x) if isinstance(x, dict) else str(x)  # noqa: E731
    anomalies = [{"id": a["anomaly_id"], "title": a["title"], "text": a["observation"], "route": f"#/anomalies/{a['anomaly_id']}", "meta": {"status": a["status"], "field": a["field"]},
                  "match": [a["title"], a["field"], a["observation"], a["why_it_matters"],
                            " ".join(told(x) for x in (a["standard_explanations"] or []) + (a["alternative_explanations"] or [])), a["anomaly_id"]]} for a in read("SELECT * FROM anomaly ORDER BY rowid")]
    cited: dict = {}
    for e in con.execute("SELECT source_id, claim_id FROM evidence_item"):
        cited.setdefault(e[0], e[1])
    sources = []
    for s in read("SELECT * FROM source ORDER BY rowid"):
        url = s["url"] or (f"https://doi.org/{s['doi']}" if s["doi"] else None)
        claim = cited.get(s["source_id"])
        sources.append({"id": s["source_id"], "title": s["title"], "text": ", ".join((s["authors"] or [])[:3]), "route": f"#/claim/{claim}" if claim else url or "",
                        "meta": {"year": s["year"], "layer": s["layer"], "url": url, "claim_id": claim}, "match": [s["title"], " ".join(s["authors"] or []), s["doi"], s["source_id"], str(s["year"] or "")]})
    evidence = [{"id": e["evidence_id"], "title": e["summary"], "text": e["summary"], "route": f"#/claim/{e['claim_id']}", "meta": {"claim_id": e["claim_id"], "stance": e["stance"], "tier": e["tier"]},
                 "match": [e["summary"], e["quote"], e["locator"]]} for e in read("SELECT * FROM evidence_item ORDER BY rowid")]
    lexicon = [{"id": str(x["id"]), "title": f"{x['esoteric']} → {x['modern']}", "scored": x["esoteric"], "text": x["note"], "route": "#/lexicon",
                "meta": {"is_real_science": bool(x["is_real_science"]) if isinstance(x["is_real_science"], int) else x["is_real_science"], "fit": x["fit"]}, "match": [x["esoteric"], x["modern"], x["note"]]} for x in read("SELECT * FROM lexicon ORDER BY rowid")]
    con.close()
    about = {}
    for d in details:
        body = (d["mainstream_reading"] or {}).get("summary") or d["notes"]
        if body:
            about[d["site_id"]] = body
    out.data("search", table({"claims": claims, "anomalies": anomalies, "sources": sources, "evidence": evidence, "lexicon": lexicon, "about": about}))


def library(out: Out):
    d = json.loads((BACKEND / "seed" / "library.json").read_text(encoding="utf-8"))
    out.data("library", table({k: d[k] for k in ("people", "claims", "works")}))


# ---------------------------------------------------------------- the sky
def mid_year(d: dict | None) -> int | None:
    """The year app.js opens the sky engine at for a dated site."""
    ys = [y for y in ((d or {}).get("from_year"), (d or {}).get("to_year")) if y is not None]
    return math.floor(sum(ys) / len(ys) + 0.5) if ys else None


def sky(out: Out, details: list[dict]) -> dict:
    sys.path.insert(0, str(BACKEND))
    import numpy as np
    from app import sky as engine, starcat

    wanted = set(range(-12999, 1, 50)) | {-2559} | {y for y in range(50, 4001, 50)} | {2000} | set(range(-18999, -12999, 1000)) | {1 - y for y in DEEP_DATES}
    for d in details:
        if d["category"] == "site" and d["lat"] is not None:
            wanted |= {y for y in map(mid_year, [d["mainstream_date"], *d["alternative_dates"]]) if y is not None and engine.MIN_YEAR <= y <= engine.MAX_YEAR}
    years = sorted(wanted)
    places: list[str] = []

    def place(name):
        if name not in places:
            places.append(name)
        return places.index(name)

    def one(year: int) -> dict:
        r = engine.compute(30.0, year, limit=250)
        exact = dict(zip(engine.star_names(r["catalogue"]), exact_decs(r["catalogue"], year)))
        stars = []
        for s in r["stars"]:
            row = [round(float(exact[s["name"]]), 9), place(s["constellation"])]
            if r["deep_time"]:
                row.append({k: s[k] for k in ("name", "vmag", "vmag_then", "uncertainty_deg", "flags")})
            stars.append(row)
        sun = [[k, round(engine.ecliptic_point_radec(lon, float(year))[1], 9), place(v["constellation"])] for (k, v), lon in zip(r["sun"].items(), (0.0, 90.0, 180.0, 270.0))]
        return {"year": year, "catalogue": r["catalogue"], "deep": r["deep_time"], "obliquity": r["obliquity"], "sun": sun, "stars": stars, **({"earth_model": r["earth_model"]} if r["deep_time"] else {})}

    def exact_decs(cat, year):
        pos = starcat.positions(cat, float(year), np.arange(starcat.arrays(cat)["n"]))
        return engine._radec(np.einsum("ij,nj->ni", engine.frame([float(year)], bias=True)[0], pos["vec"]))[1]

    names = [{"name": n, "vmag": s.get("vmag")} for n, s in engine.catalogue()["stars"].items()]
    near = [y for y in years if y >= -12999]
    at = [one(y) for y in near]
    out.data("sky-dates", table({"wheel": engine.precession(-12999, 3000), "constellations": places, "stars": names, "at": at}))
    for y in years:
        if y >= -12999:
            continue
        deep = y < engine.DEEP_BEFORE
        lo = max(engine.MIN_YEAR, y - 13000)  # the window app.js asks for
        places = []
        at = [one(y)]
        out.data(f"sky/{y}", table({"wheel": engine.precession(lo, min(3000, lo + 26000), at=y if deep else None), "constellations": places, "stars": names, "at": at,
                                    **({"flag_text": starcat.FLAG_TEXT} if deep else {})}))
    return {"sky_dates": years, "sky_range": [engine.MIN_YEAR, engine.MAX_YEAR]}


# ---------------------------------------------------------------- the page
def page(out: Out, about: dict):
    for f in FRONTEND.iterdir():
        if f.is_file() and f.suffix in PAGE_FILES:
            shutil.copy(f, out.folder / f.name)
    for f in (FRONTEND / "vendor").rglob("*"):
        if f.is_file():
            to = out.folder / f.relative_to(FRONTEND)
            to = to if to.suffix else to.with_name(to.name + ".txt")
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, to)
    shutil.copy(ROOT / "THIRD_PARTY_NOTICES.md", out.folder / "third-party-notices.txt")
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")

    def swap(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise SystemExit(f"index.html no longer holds {old!r} once; fix page() in this tool.")
        html = html.replace(old, new)

    words = SEARCH_WORDS.format(sites=f"{about['sites']:,}")
    if len(words) > 600:
        raise SystemExit("The description is over 600 characters.")
    swap("<title>Truth-Decoder</title>", f'<title>{TITLE}</title>\n  <meta name="claude:search" content="{words}">')
    swap(", viewport-fit=cover", "")
    inline = dumps(about).replace("<", "\\u003c")
    swap('  <script src="app.js"></script>', f'  <script type="application/json" id="web-view-about">{inline}</script>\n  <script src="webview.js"></script>\n  <script src="app.js"></script>')
    (out.folder / "index.html").write_text(html, encoding="utf-8", newline="\n")


def manifest(out: Out, about: dict) -> dict:
    files = []
    for f in sorted(p for p in out.folder.rglob("*") if p.is_file()):
        raw = f.read_bytes()
        files.append({"as": f.relative_to(out.folder).as_posix(), "path": str(f.resolve()), "bytes": len(raw), "zipped": len(gzip.compress(raw, 6, mtime=0))})
    size = lambda names, k: sum(x[k] for x in files if x["as"] in names)  # noqa: E731
    first = {"index.html", "data/dashboard.json", *re.findall(r'<(?:script src|link rel="stylesheet" href)="([^":]+)"', (out.folder / "index.html").read_text(encoding="utf-8"))}
    m = {"title": TITLE, "built": about["built"], "files": len(files), "bytes": sum(x["bytes"] for x in files), "zipped": sum(x["zipped"] for x in files), "largest": max(files, key=lambda x: x["bytes"])["as"],
         "first_load": {"files": sorted(first), "bytes": size(first, "bytes"), "zipped": size(first, "zipped")}, "list": files}
    too_much = [x["as"] for x in files if x["bytes"] > MAX_FILE]
    if len(files) > MAX_FILES or m["bytes"] > MAX_ALL or too_much:
        raise SystemExit(f"More than the host takes: {len(files)} files, {m['bytes']:,} bytes, too large: {too_much or 'none'}.")
    out.folder.with_name(f"{out.folder.name}.manifest.json").write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="folder for the files; emptied first")
    ap.add_argument("--port", type=int, help="port for the app while building; any free one by default")
    ap.add_argument("--queries", type=int, default=200, help="random questions to compare with the app's own answers (default 200)")
    ap.add_argument("--seed", type=int, default=1, help="which random questions")
    a = ap.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("Stopped."))  # so the app started here stops too
    out = Out(a.out.resolve())
    app = App(a.port)
    try:
        check_addresses(app)
        summaries = every_site(app)
        about = {"built": datetime.date.today().isoformat(), "shelves": SHELVES, "sites": len(summaries), "kept": whole(app, out),
                 "health": {k: v for k, v in app.get("/api/health").items() if k in ("status", "claims")}}
        details = atlas(app, out, summaries)
        about["kept"] |= physical(app, out, details)
        search_words(app, out, details)
        library(out)
        about |= sky(out, details)
        page(out, about)
        m = manifest(out, about)
        first = m["first_load"]
        print(f"{m['files']} files, {m['bytes'] / 1e6:.1f} MB ({m['zipped'] / 1e6:.1f} MB zipped). First load {first['bytes'] / 1e3:.0f} KB ({first['zipped'] / 1e3:.0f} KB zipped). Largest: {m['largest']}.")
        if a.queries:
            sys.stdout.flush()
            if subprocess.run(["node", str(ROOT / "tools" / "web_view_check.js"), str(out.folder), app.base, str(a.queries), str(a.seed)]).returncode:
                raise SystemExit("The copy doesn't answer as the app does; don't publish it.")
    finally:
        app.close()


if __name__ == "__main__":
    main()
