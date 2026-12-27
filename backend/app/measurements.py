"""What has been measured at each place, part by part: sound first, then where stone, wear and precision differ, with maps.

Read-only, from seed/physical (sound.json, maps.json, scans.json, made by scripts/build_physical.py). Results that disagree
stay side by side with their authors. A part nobody tested is listed as untested, never filled in. Nothing here changes a
claim's verdict; only evidence filed on the claim does."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from app.sites import fold

FOLDER = Path(__file__).resolve().parents[1] / "seed" / "physical"
LAYERS = ("sound", "stone", "wear", "precision")

_lock = threading.Lock()
_loaded: Measurements | None = None


def _figures(r: dict) -> set:
    """Every number printed in one result."""
    decay = r.get("decay") or {}
    return {x for x in [*r.get("hz", []), *(r.get("height") or []), *(v for _, v in decay.get("list", [])), *(v for row in decay.get("rows", {}).values() for v in row), *(r.get("level_db") or {}).values()] if isinstance(x, (int, float))}


def kind_of(place: dict, cell: dict) -> str:
    """Whether a tile's figure was measured, calculated or only claimed: as the file says, or else as the results for that part
    say that print the same number. A figure that no result prints comes from the study's own test, so it is a measured one."""
    if cell.get("kind"):
        return cell["kind"]
    words = {w for w in fold(cell["part"]).split() if len(w) > 2}
    said = {r["kind"] for x in place.get("parts", []) if words & set(fold(x["part"]).split()) for r in x["results"] if {cell["lo"], cell["hi"]} <= _figures(r)}
    return next((k for k in ("measured", "calculated", "claimed") if k in said), "measured")


class Measurements:
    def __init__(self, sound: dict, maps: dict, scans: dict):
        self.about, self.places, self.claims_checked = sound["about"], sound["places"], sound["claims_checked"]
        self.scans, self.scans_about = scans["scans"], scans["about"]
        self.maps: dict[str, list] = {}
        for m in maps["maps"]:
            self.maps.setdefault(m["place"], []).append(m)
        for p in self.places:
            for x in p.get("parts", []):
                for r in x["results"]:
                    r.setdefault("check", "unconfirmed")
            for d in p.get("differences", []):
                for c in d["cells"]:
                    if c.get("lo") is not None:
                        c["kind"] = kind_of(p, c)
        self.place = {p["id"]: p for p in self.places}
        self.by_qid = {p["qid"]: p for p in self.places if p.get("qid")}
        self.scans_by_name = {fold(k): v for k, v in self.scans.items()}


def load() -> Measurements:
    global _loaded
    if _loaded is None:
        with _lock:
            if _loaded is None:
                _loaded = Measurements(*(json.loads((FOLDER / f"{n}.json").read_text(encoding="utf-8")) for n in ("sound", "maps", "scans")))
    return _loaded


def summary(p: dict) -> dict:
    """One place in a line: how many results of each kind, how many parts were tested and weren't, and what differs."""
    results = [r for x in p.get("parts", []) for r in x["results"]]
    kinds = {k: sum(r["kind"] == k for r in results) for k in ("measured", "calculated", "claimed")}
    tested = sum(any(r["kind"] == "measured" for r in x["results"]) for x in p.get("parts", []))
    layers = [k for k in LAYERS if any(d["layer"] == k for d in p.get("differences", [])) or (k == "sound" and results)]
    return {"id": p["id"], "name": p["name"], "qid": p.get("qid"), "results": kinds, "parts_measured": tested, "untested": len(p.get("untested", [])), "differences": len(p.get("differences", [])),
            "maps": len(load().maps.get(p["id"], [])), "layers": layers}


def listing() -> dict:
    lib = load()
    rows = [summary(p) for p in lib.places]
    rows.sort(key=lambda r: (-r["maps"], -r["differences"] - sum(r["results"].values()), r["name"]))
    return {"places": rows, "about": lib.about, "claims_checked": lib.claims_checked}


def one(place_id: str) -> dict | None:
    lib = load()
    p = lib.place.get(place_id)
    if p is None:
        return None
    empty = {"parts": [], "untested": [], "differences": [], "recordings": [], "search_note": None}
    return {**empty, **p, "summary": summary(p), "maps": lib.maps.get(place_id, []), "about": lib.about}


def for_site(qid: str | None, name: str | None) -> dict:
    """What a site page shows: a link to its measurements, and the scans that can be opened or downloaded."""
    lib = load()
    p = lib.by_qid.get(qid or "")
    return {"measured": summary(p) if p else None, "scans": lib.scans_by_name.get(fold(name), []), "scans_about": lib.scans_about}
