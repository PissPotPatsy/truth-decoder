"""Build the site files the app ships with (backend/seed/sites/*.json).

  python -m scripts.build_site_seed --download                   fetch Wikidata (and OpenStreetMap) now
  python -m scripts.build_site_seed --wikidata-dir DIR --osm FILE  build from saved query results
  python -m scripts.build_site_seed                              rebuild the researched list, and put known slips in the
                                                                 shipped Wikidata lists right (site_sources.put_right)

Inputs:
- seed/sites/research/*.json: the researched core list (dates, alternative dates, orientations, sources).
- Wikidata: every item that is an instance of a megalith class, with coordinates (CC0).
- OpenStreetMap: every feature tagged as a megalith (ODbL; credit "© OpenStreetMap contributors").
- Optional: Natural Earth country polygons, to fill in the country where a source doesn't give one.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import site_sources as src  # noqa: E402
from app.sites import SEED_DIR, KINDS  # noqa: E402

RESEARCH = SEED_DIR / "research"
COUNTRY_ALIASES = {"Czechia": "Czech Republic", "United States of America": "United States", "Republic of Korea": "South Korea",
                   "South Korea": "South Korea", "Republic of the Congo": "Republic of the Congo", "eSwatini": "Eswatini",
                   "Republic of Serbia": "Serbia", "The Bahamas": "The Bahamas", "Turkey": "Turkey", "Macedonia": "North Macedonia"}


def curated_records() -> list[dict]:
    out = []
    for f in sorted(RESEARCH.glob("*.json")):
        for r in json.loads(f.read_text(encoding="utf-8")):
            qid = r.get("wikidata")
            obj = r.get("category") == "object"
            rec = {k: r.get(k) for k in ("name", "alt_names", "lat", "lon", "country", "kinds", "megalithic", "status",
                                         "mainstream_date", "alternative_dates", "orientations", "notes", "category",
                                         "material", "found_at", "held_at", "mainstream_reading", "alternative_readings")}
            rec = {k: v for k, v in rec.items() if v is not None or k in ("lat", "lon")}
            rec["kinds"] = [k for k in r.get("kinds") or [] if k in KINDS]
            local = f"curated:obj:{r['name']}" if obj else f"curated:{f.stem}:{r['name']}"
            rec["keys"] = [f"wd:{qid}"] if qid else [local.replace(" ", "_")[:110]]
            rec["external_ids"] = {k: v for k, v in {"wikidata": qid, "enwiki": r.get("enwiki")}.items() if v}
            url = f"https://en.wikipedia.org/wiki/{r['enwiki'].replace(' ', '_')}" if r.get("enwiki") else (
                f"https://www.wikidata.org/wiki/{qid}" if qid else "")
            rec["source"] = {"origin": "curated", "record": qid or r["name"], "url": url, "name": f"research/{f.name}",
                             "license": "Truth-Decoder research notes; see each date's and orientation's own source"}
            out.append(rec)
    return out


def _load(d: Path, name: str) -> list:
    p = d / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def wikidata_from_dir(d: Path) -> list[dict]:
    return src.assemble_wikidata(_load(d, "wd_base"), _load(d, "wd_cls"), _load(d, "wd_country"), _load(d, "wd_wp"),
                                 _load(d, "wd_other"), _load(d, "wd_osm"), _load(d, "wd_period"), _load(d, "wd_heritage"))


def objects_from_dir(d: Path) -> list[dict]:
    """Saved results of site_sources.OBJECT_QUERIES (base.json with item/label/cl, then one file per query)."""
    base = _load(d, "base")
    labels = _load(d, "cls_labels") or {}
    if labels:  # base rows saved with class ids rather than labels
        base = [dict(r, cl=r.get("cl") or labels.get(r.get("cls"), "")) for r in base]
    return src.assemble_wikidata_objects(base, **{n: _load(d, n) for n in src.OBJECT_QUERIES})


def osm_from_file(p: Path) -> list[dict]:
    data = json.loads(p.read_text(encoding="utf-8"))
    els = data["elements"]
    els = list(els.values()) if isinstance(els, dict) else els
    return [r for r in (src.osm_element_record(el) for el in els) if r]


class Countries:
    """Point-in-polygon country lookup from Natural Earth admin-0 polygons."""

    def __init__(self, path: Path, known: set[str]):
        self.polys = []
        for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
            p = f["properties"]
            name = next((n for n in (p.get("NAME_EN"), p.get("ADMIN"), p.get("NAME")) if n in known), None) \
                or COUNTRY_ALIASES.get(p.get("ADMIN")) or p.get("NAME_EN") or p.get("ADMIN")
            g = f["geometry"]
            rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in rings:
                outer = np.array(poly[0])
                self.polys.append((name, outer, outer[:, 0].min(), outer[:, 0].max(), outer[:, 1].min(), outer[:, 1].max()))

    @staticmethod
    def _inside(x, y, ring):
        xs, ys = ring[:, 0], ring[:, 1]
        x0, y0, x1, y1 = xs, ys, np.roll(xs, -1), np.roll(ys, -1)
        cond = (y0 > y) != (y1 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
        return bool(np.count_nonzero(cond & (x < xi)) % 2)

    def find(self, lat, lon):
        for name, ring, a, b, c, d in self.polys:
            if a <= lon <= b and c <= lat <= d and self._inside(lon, lat, ring):
                return name
        return None


def _compact(r: dict) -> dict:
    """Drop empty fields, and per-record source details the file's header already gives."""
    out = {k: v for k, v in r.items() if v not in (None, "", [], {})}
    if "external_ids" in out:
        out["external_ids"] = {k: v for k, v in out["external_ids"].items() if v}
    if out.get("source", {}).get("origin") in ("wikidata", "osm"):
        out["source"] = {"origin": out["source"]["origin"], "record": out["source"]["record"]}
        out.pop("external_ids", None) if set(out.get("external_ids", {})) <= {"wikidata", "osm"} else None
    return out


def write(name: str, records: list[dict], **meta):
    path = SEED_DIR / name
    body = {**meta, "count": len(records), "records": [_compact(r) for r in records]}
    path.write_text(json.dumps(body, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{path.name}: {len(records)} records, {path.stat().st_size / 1e6:.2f} MB")


def write_curated(records: list[dict], fetched: str):
    """Write the researched list, keeping the old version of every record that changed in curated_history.json. The app uses
    those to tell older research, which an update replaces, from what people and skills added, which it keeps."""
    path, hist = SEED_DIR / "curated.json", SEED_DIR / "curated_history.json"
    old = json.loads(path.read_text(encoding="utf-8"))["records"] if path.exists() else []
    history = json.loads(hist.read_text(encoding="utf-8"))["records"] if hist.exists() else []
    now = {r["keys"][0]: _compact(r) for r in records}
    history += [r for r in old if r["keys"][0] in now and r != now[r["keys"][0]] and r not in history]
    write("curated.json", records, scope="megalithic", fetched=fetched, license="see each record's sources",
          source="Researched list (seed/sites/research)")
    write("curated_history.json", history, source="Earlier shipped versions of researched records that have changed since")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--download", action="store_true", help="fetch Wikidata and OpenStreetMap now")
    ap.add_argument("--wikidata-dir", type=Path, help="folder of saved Wikidata query results (wd_base.json, ...)")
    ap.add_argument("--osm", type=Path, help="saved Overpass result (elements)")
    ap.add_argument("--objects-dir", type=Path, help="folder of saved Wikidata artefact query results (base.json, wp.json, ...)")
    ap.add_argument("--countries", type=Path, help="Natural Earth admin-0 countries GeoJSON, to fill missing countries")
    ap.add_argument("--fetched", default=time.strftime("%Y-%m-%d"), help="date the data was fetched")
    a = ap.parse_args()
    cur = curated_records()
    wd = src.wikidata_records() if a.download else (wikidata_from_dir(a.wikidata_dir) if a.wikidata_dir else [])
    osm = []
    if a.download:
        try:
            osm = src.osm_records(on_tile=lambda t, n: print("tile", t, n, flush=True))
        except src.FetchError as e:
            print("OpenStreetMap skipped:", e)
    elif a.osm:
        osm = osm_from_file(a.osm)
    objs = src.wikidata_object_records() if a.download else (objects_from_dir(a.objects_dir) if a.objects_dir else [])
    if a.countries:
        known = {r["country"] for r in cur + wd if r.get("country")}
        cs = Countries(a.countries, known)
        names = {p[0] for p in cs.polys}
        filled = 0
        for r in wd + osm + objs:
            if r.get("country") not in names and r.get("lat") is not None:  # missing, or a region rather than a country
                found = cs.find(r["lat"], r["lon"])
                if found:
                    r["country"], filled = found, filled + 1
        print("countries filled:", filled)
    write_curated(cur, a.fetched)
    for name, records in (("wikidata_megalithic.json", wd), ("wikidata_objects.json", objs)):
        path = SEED_DIR / name
        if not records and path.exists():
            shipped = json.loads(path.read_text(encoding="utf-8"))
            records = src.put_right(shipped.pop("records"))
            shipped.pop("count", None)
            write(name, records, **shipped)
    if wd:
        write("wikidata_megalithic.json", wd, scope="megalithic", fetched=a.fetched, license="CC0-1.0",
              source="Wikidata: instances of megalith classes with coordinates")
    if objs:
        write("wikidata_objects.json", objs, scope="objects", fetched=a.fetched, license="CC0-1.0",
              source="Wikidata: archaeological artefacts with an English Wikipedia article")
    if osm:
        write("osm_megalithic.json", osm, scope="megalithic", fetched=a.fetched, license="ODbL-1.0 (© OpenStreetMap contributors)",
              source="OpenStreetMap: features tagged megalith_type, site_type=megalith or archaeological_site=megalith")


if __name__ == "__main__":
    main()
