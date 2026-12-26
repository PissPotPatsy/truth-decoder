"""The site gazetteer: every megalith and archaeological site the app knows, merged from many sources.

Records arrive from curated research, Wikidata, OpenStreetMap, files, people and skills, all in one shape (see
`normalise`). `merge` matches each record to a site already on file, first by its identifiers (wd:Q123, osm:n456),
then by name and distance, so a refresh updates places instead of duplicating them and a place seen for the first
time is recorded as new. Imports never delete anything: a site that drops out of a source stays on file.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from sqlalchemy import false, func, or_

from app.models import Analysis, Anomaly, Claim, Site, SiteImport, SiteKey

SEED_DIR = Path(__file__).resolve().parent.parent / "seed" / "sites"

KINDS = {
    "megalith": "Megalith", "dolmen": "Dolmen", "menhir": "Standing stone", "stone_circle": "Stone circle",
    "stone_row": "Stone row", "passage_tomb": "Passage tomb", "chamber_tomb": "Chamber tomb", "gallery_grave": "Gallery grave",
    "court_tomb": "Court tomb", "wedge_tomb": "Wedge tomb", "portal_tomb": "Portal tomb", "cairn": "Cairn", "henge": "Henge",
    "cist": "Cist", "megalithic_temple": "Megalithic temple", "enclosure": "Enclosure", "pyramid": "Pyramid",
    "megalithic_masonry": "Megalithic masonry", "statue": "Statue", "stele": "Stele", "stone_jar": "Stone jars",
    "nuraghe": "Nuraghe", "taula": "Taula", "naveta": "Naveta", "talaiot": "Talaiot", "trilithon": "Trilithon",
    "platform": "Platform", "ship_setting": "Ship setting", "observatory": "Observatory", "earthwork": "Earthwork",
    "rock_cut": "Rock-cut", "submerged": "Submerged", "natural_formation": "Natural formation", "rock_art": "Rock art",
    "labyrinth": "Stone labyrinth", "archaeological_site": "Archaeological site",
    # objects: artefacts, tools, devices and texts
    "device": "Device", "mechanism": "Mechanism", "astronomical_instrument": "Astronomical instrument", "calendar": "Calendar",
    "counting_device": "Counting device", "tool": "Tool", "vessel": "Vessel", "metalwork": "Metalwork", "weapon": "Weapon",
    "figurine": "Figurine", "relief": "Relief", "inscription": "Inscription", "text": "Text", "map": "Map", "seal": "Seal",
    "tablet": "Tablet", "ritual_object": "Ritual object", "stone_sphere": "Stone sphere", "jewellery": "Jewellery",
    "textile": "Textile", "human_remains": "Human remains", "hoard": "Hoard", "sarcophagus": "Sarcophagus", "vehicle": "Boat or vehicle", "artefact": "Artefact",
    "other": "Other",
}
OBJECT_KINDS = {"device", "mechanism", "astronomical_instrument", "calendar", "counting_device", "tool", "vessel", "metalwork", "weapon",
                "figurine", "relief", "inscription", "text", "map", "seal", "tablet", "ritual_object", "stone_sphere", "jewellery",
                "textile", "human_remains", "hoard", "sarcophagus", "vehicle", "artefact"}
CATEGORIES = {"site": "Sites and monuments", "object": "Objects, tools and devices"}
# The main kind shown for a site: the most specific one it has.
KIND_ORDER = ["pyramid", "megalithic_temple", "stone_circle", "stone_row", "henge", "passage_tomb", "court_tomb", "wedge_tomb",
              "portal_tomb", "gallery_grave", "dolmen", "chamber_tomb", "nuraghe", "taula", "naveta", "talaiot", "trilithon",
              "ship_setting", "menhir", "statue", "stele", "stone_jar", "megalithic_masonry", "enclosure", "observatory",
              "platform", "cairn", "cist", "submerged", "rock_cut", "earthwork", "natural_formation", "rock_art", "labyrinth",
              "megalith", "archaeological_site",
              "mechanism", "astronomical_instrument", "calendar", "counting_device", "device", "map", "tablet", "inscription", "text",
              "tool", "vessel", "metalwork", "weapon", "figurine", "relief", "seal", "ritual_object", "stone_sphere", "jewellery",
              "textile", "human_remains", "hoard", "sarcophagus", "vehicle", "artefact", "other"]
STATUSES = {
    "established": "Dated and described by published research",
    "contested_date": "The mainstream date is challenged by a published alternative",
    "contested_origin": "Whether people made it is disputed",
    "contested_interpretation": "What it is or what it was for is disputed",
    "contested_authenticity": "Whether it is genuine is disputed",
    "forgery": "Published scholarship judges it a modern forgery or hoax",
    "natural_object": "The mainstream view is that it is natural, not made by people",
    "recorded": "Recorded by a public database; not yet researched here",
    "reported": "Reported by a person or skill; not yet confirmed by an independent source",
}
ORIGINS = ("curated", "wikidata", "osm", "file", "user", "skill", "seed")
# Lower is trusted more for a site's name and position.
RANK = {"curated": 0, "wikidata": 1, "osm": 2, "file": 3, "skill": 4, "user": 4}
PEOPLE = {"user", "skill", "file"}  # what came from a person or a skill rather than from research or a public database
LICENSES = {"wikidata": "CC0-1.0", "osm": "ODbL-1.0 (© OpenStreetMap contributors)", "curated": "Truth-Decoder research notes"}
STOP = {"the", "of", "de", "du", "la", "le", "les", "des", "di", "del", "della", "da", "do", "dos", "das", "und", "and", "et", "y", "e",
        "a", "an", "l", "d", "s", "von", "van", "het", "en"}
MOON_INCLINATION = 5.145   # degrees, the Moon's orbit to the ecliptic
MOON_PARALLAX = 0.95       # degrees, the Moon's horizontal parallax


class SiteError(ValueError):
    """A record or request the gazetteer can't use; the message says why."""


def _now():
    return datetime.now(timezone.utc)


# Latin letters that don't come apart into a plain letter and an accent.
PLAIN = str.maketrans({"ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i", "ħ": "h", "ŧ": "t"})
# Dropped: accents (Latin, Greek, Cyrillic), Hebrew and Arabic points, letter-like apostrophes such as the ʻokina, invisible joiners.
ACCENTS = re.compile("[\u0300-\u036f\u0483-\u0489\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7\u0610-\u061a\u064b-\u065f\u0670"
                     "\u02b0-\u02ff\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f\u200b-\u200d\ufeff\u00ad]")
# Vowel signs and the like in other scripts are part of the word.
SIGNS = "".join(chr(c) for c in range(0x0900, 0x10000) if unicodedata.category(chr(c)).startswith("M"))
NOT_WORD = re.compile(f"[^\\w{SIGNS}]+|_+")


def fold(text: str | None) -> str:
    """Lowercase, accents removed, punctuation to spaces, letters of every script kept: for matching and search.
    'Großsteingrab', 'Grosssteingrab' and 'Grossteingrab' all read the same."""
    t = str(text or "")
    if t.isascii():
        t = re.sub(r"[^a-z0-9]+", " ", t.lower())
    else:
        t = ACCENTS.sub("", unicodedata.normalize("NFKD", t).casefold().translate(PLAIN))
        t = NOT_WORD.sub(" ", unicodedata.normalize("NFC", t))
    return re.sub(r"sss+", "ss", t).strip()


ROMAN = {r: str(i + 1) for i, r in enumerate("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split())}
COMPASS = set("north south east west northern southern eastern western nord sud est ouest norte sur sul este oeste ost west ovest "
              "noord zuid oost norra sodra ostra vastra nordre sondre ostre vestre".split())


def tokens(name: str | None) -> set[str]:
    return {ROMAN.get(w, w) for w in fold(name).split() if w not in STOP and (len(w) > 1 or w.isdigit() or w in ROMAN or not w.isascii())}


def which_one(name: str | None) -> set[str]:
    """What tells one monument of a group from the next: its numbers (II is 2), single letters and compass words."""
    return {ROMAN.get(w, w) for w in fold(name).split()
            if w.isdigit() or w in ROMAN or w in COMPASS or (len(w) == 1 and w.isascii() and w not in STOP)}


def name_match(a: str | None, b: str | None) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


# '12.000 BP' is 12,000 to one reader and 12 to another.
DOTTED_THOUSANDS = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d.])(?!\s*(?:thousand|million|billion))", re.I)


def year_value(v) -> int | None:
    """'3200 BC' -> -3199 (astronomical), 'AD 600' -> 600, 'c. 15 BC', '12,000 BP', '66 million years ago'; numbers pass through.
    None when it can't be read, could mean two things ('12.000 BP'), or lies before the universe."""
    if isinstance(v, str) and DOTTED_THOUSANDS.search(v):
        return None
    try:
        y = _read_year(v)
        return None if y is None or abs(y) > 2e10 else int(round(y))
    except (ValueError, OverflowError):
        return None


def _read_year(v) -> float | None:
    from app.skills import _year

    y = _year(v)
    if y is None and isinstance(v, str):
        s = v.replace(",", "")
        m = re.search(r"([\d.]+)\s*(million|billion)\s*years", s, re.I)
        bp = re.search(r"([\d.]+)\s*(?:thousand\s*)?(?:years?\s*)?(?:BP|ago)\b", s, re.I)
        if m:
            y = 1950 - float(m.group(1)) * (1e6 if m.group(2).lower() == "million" else 1e9)
        elif bp:
            k = 1000 if re.search(r"thousand", bp.group(0), re.I) else 1
            y = 1950 - float(bp.group(1)) * k
        else:
            from app.skill_checks import _parse_date

            r = _parse_date(v)
            y = r[0] if r else None
    return y


def date_label(y: int | None) -> str | None:
    """A year for people: '3200 BC', 'AD 600', '12,000 BC', or '66 million years ago' for geological ages."""
    from app.sky import year_label

    if y is None:
        return None
    if y < -1_000_000:
        ago = 1950 - y
        return f"{ago / 1e9:.3g} billion years ago" if ago >= 1e9 else f"{ago / 1e6:.3g} million years ago"
    return year_label(y)


def date_mid(d: dict | None) -> int | None:
    if not d:
        return None
    a, b = year_value(d.get("from")), year_value(d.get("to"))
    if a is None and b is None:
        return None
    if a is None or b is None:
        return a if b is None else b
    return int(round((a + b) / 2))


def distance_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6_371_000 * 2 * math.asin(min(1.0, math.sqrt(h)))


# ---------------------------------------------------------------- records
def _clean_list(v, limit=20, size=200) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        v = [v]
    out = []
    for x in v:
        x = str(x).strip()[:size]
        if x and x not in out:
            out.append(x)
    return out[:limit]


def _source_ref(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    url = str(v.get("url") or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        url = ""
    title = str(v.get("title") or "").strip()[:300]
    return {"title": title, "url": url[:1000]} if (title or url) else None


def _date(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    out = {"from": v.get("from"), "to": v.get("to"), "basis": str(v.get("basis") or "")[:600], "source": _source_ref(v.get("source"))}
    for k in ("from", "to"):
        if isinstance(out[k], str) and (m := DOTTED_THOUSANDS.search(out[k])):
            raise SiteError(f"The date {out[k][:80]!r} could mean two different numbers; write it with a comma, like "
                            f"{DOTTED_THOUSANDS.sub(m.group(0).replace('.', ','), out[k][:80])}.")
        if out[k] is not None and year_value(out[k]) is None:
            raise SiteError(f"Can't read the date {str(out[k])[:80]!r}; write it like 3200 BC or AD 600.")
    if "proposed_by" in v:
        out["proposed_by"] = str(v.get("proposed_by") or "")[:200]
    return out


def _degrees(v) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        raise SiteError(f"Can't read the angle {str(v)[:40]!r}; give it in degrees, as a number.") from None


def _orientation(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    az = _degrees(v.get("azimuth_deg", v.get("azimuth")))
    if az is not None:
        if not 0 <= az < 360:
            raise SiteError("An azimuth is in degrees east of true north, from 0 to 360.")
    alt = _degrees(v.get("horizon_altitude_deg", v.get("horizon_altitude")))
    out = {"feature": str(v.get("feature") or "")[:200], "azimuth_deg": az,
           "horizon_altitude_deg": alt, "claimed_target": str(v.get("claimed_target") or "")[:300],
           "source": _source_ref(v.get("source"))}
    if isinstance(v.get("azimuth_range_deg"), list) and len(v["azimuth_range_deg"]) == 2:
        out["azimuth_range_deg"] = [_degrees(x) for x in v["azimuth_range_deg"]]
    if v.get("added_by"):
        out["added_by"] = str(v["added_by"])[:120]
    return out


def normalise(rec: dict, origin: str | None = None) -> dict:
    """Check and tidy one record from any source. Raises SiteError for records the gazetteer can't place."""
    origin = origin or rec.get("origin") or (rec.get("source") or {}).get("origin")
    if origin not in RANK:
        raise SiteError(f"Unknown origin {origin!r}.")
    name = str(rec.get("name") or "").strip()[:200]
    category = rec.get("category") or ("object" if set(rec.get("kinds") or []) & OBJECT_KINDS and not set(rec.get("kinds") or []) - OBJECT_KINDS - {"statue", "stele", "other"} else "site")
    if category not in CATEGORIES:
        raise SiteError("Category must be site or object.")
    found = rec.get("found_at") if isinstance(rec.get("found_at"), dict) else None
    lat, lon = rec.get("lat"), rec.get("lon")
    if lat is None and found and found.get("lat") is not None:
        lat, lon = found.get("lat"), found.get("lon")  # an object is mapped where it was found
    if lat is not None or lon is not None:
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            raise SiteError(f"{name or 'A record'}: latitude and longitude must be numbers.") from None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            raise SiteError(f"{name or 'A record'}: the position {lat}, {lon} is out of range.")
    elif origin != "curated" and category == "site":
        raise SiteError(f"{name or 'A record'} has no position. Give a latitude and longitude.")
    kinds = [k for k in _clean_list(rec.get("kinds"), 8, 40) if k in KINDS] or (["megalith"] if category == "site" else ["artefact"])
    keys = [k for k in _clean_list(rec.get("keys"), 20, 120) if re.match(r"^[a-z]+:[A-Za-z0-9_.:-]+$", k)]
    ext = rec.get("external_ids") or {}
    if ext.get("wikidata") and f"wd:{ext['wikidata']}" not in keys:
        keys.append(f"wd:{ext['wikidata']}")
    for o in ext.get("osm") or []:
        if f"osm:{o}" not in keys:
            keys.append(f"osm:{o}")
    ext = dict(ext)
    for k in keys:  # identifiers given only as keys still show as links
        ns, _, val = k.partition(":")
        if ns == "wd" and not ext.get("wikidata"):
            ext["wikidata"] = val
        elif ns == "osm" and val not in (ext.get("osm") or []):
            ext["osm"] = [*(ext.get("osm") or []), val]
    if not name and not keys:
        raise SiteError("A record needs a name or an identifier.")
    src = rec.get("source") or {}
    record = str(src.get("record") or (keys[0].partition(":")[2] if keys else ""))[:120]
    url = str(src.get("url") or "")
    if not url and origin == "wikidata" and re.match(r"^Q\d+$", record):
        url = f"https://www.wikidata.org/wiki/{record}"
    elif not url and origin == "osm" and re.match(r"^[nwr]\d+$", record):
        url = f"https://www.openstreetmap.org/{ {'n': 'node', 'w': 'way', 'r': 'relation'}[record[0]] }/{record[1:]}"
    out = {
        "origin": origin, "category": category, "name": name, "alt_names": [n for n in _clean_list(rec.get("alt_names")) if n != name],
        "lat": None if lat is None else round(lat, 6), "lon": None if lon is None else round(lon, 6),
        "country": (str(rec.get("country")).strip()[:80] or None) if rec.get("country") else None,
        "kinds": kinds, "megalithic": bool(rec.get("megalithic", category == "site")),
        "material": (str(rec.get("material")).strip()[:200] or None) if rec.get("material") else None,
        "held_at": (str(rec.get("held_at")).strip()[:200] or None) if rec.get("held_at") else None,
        "periods": _clean_list(rec.get("periods"), 10, 80), "heritage": _clean_list(rec.get("heritage"), 10, 160),
        "keys": keys, "external_ids": {k: v for k, v in ext.items() if k in ("wikidata", "osm", "enwiki", "pleiades", "other") and v},
        "source": {"origin": origin, "record": record, "url": url[:1000], "license": str(src.get("license") or LICENSES.get(origin, ""))[:160],
                   "name": str(src.get("name") or "")[:160]},
    }
    if origin in ("curated", "user", "skill"):
        status = rec.get("status") or ("reported" if origin in ("user", "skill") else "established")
        if status not in STATUSES:
            raise SiteError(f"Status must be one of {', '.join(STATUSES)}.")
        out.update({"status": status, "mainstream_date": _date(rec.get("mainstream_date")),
                    "alternative_dates": [d for d in (_date(x) for x in (rec.get("alternative_dates") or [])[:20]) if d],
                    "orientations": [o for o in (_orientation(x) for x in (rec.get("orientations") or [])[:30]) if o],
                    "mainstream_reading": _reading(rec.get("mainstream_reading")),
                    "alternative_readings": [r for r in (_reading(x) for x in (rec.get("alternative_readings") or [])[:20]) if r],
                    "found_at": _found(found),
                    "notes": str(rec.get("notes") or "")[:2000]})
    else:  # public databases: what they say an object is, when it was made and where it was found fill gaps only
        out.update({"mainstream_date": _date(rec.get("mainstream_date")), "mainstream_reading": _reading(rec.get("mainstream_reading")),
                    "found_at": _found(found)})
        if rec.get("status") in ("contested_interpretation", "contested_date"):
            out["status"] = rec["status"]
        if origin == "file":
            out.update({"orientations": [o for o in (_orientation(x) for x in (rec.get("orientations") or [])[:30]) if o],
                        "notes": str(rec.get("notes") or "")[:2000]})
    return out


def _reading(v) -> dict | None:
    """What an object is or does, as one account gives it."""
    if not isinstance(v, dict) or not str(v.get("summary") or "").strip():
        return None
    out = {"summary": str(v["summary"]).strip()[:1200], "source": _source_ref(v.get("source"))}
    if v.get("proposed_by"):
        out["proposed_by"] = str(v["proposed_by"])[:200]
    if v.get("added_by"):
        out["added_by"] = str(v["added_by"])[:120]
    return out


def _found(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    out = {"place": str(v.get("place") or "")[:300] or None, "how": str(v.get("how") or "")[:600] or None,
           "source": _source_ref(v.get("source"))}
    y = v.get("year_found")
    if isinstance(y, (int, float)) or (isinstance(y, str) and y.strip().lstrip("-").isdigit()):
        out["year_found"] = int(y)
    elif y:
        out["year_found"] = str(y)[:40]
    for k in ("lat", "lon"):
        if v.get(k) is not None:
            try:
                out[k] = round(float(v[k]), 6)
            except (TypeError, ValueError):
                pass
    if v.get("site_id"):
        out["site_id"] = str(v["site_id"])[:60]
    return out if any(out.get(k) for k in ("place", "how", "year_found", "lat")) else None


def _site_id(rec: dict) -> str:
    pre = "OBJ" if rec.get("category") == "object" else "SITE"
    for k in rec["keys"]:
        ns, _, val = k.partition(":")
        if ns == "wd":
            return f"{pre}-{val}"
        if ns == "osm":
            return f"{pre}-OSM-{val.upper()}"
    h = hashlib.sha1(f"{fold(rec['name'])}|{rec['lat']}|{rec['lon']}".encode()).hexdigest()[:10]
    return f"{pre}-{h.upper()}"


def _search_text(site) -> str:
    parts = [site.name, *site.alt_names, site.country or "", *(KINDS.get(k, k) for k in site.kinds), site.site_id,
             site.material or "", site.held_at or "", ((site.found_at or {}).get("place") or "")]
    return fold(" ".join(parts))


def _main_kind(kinds: list[str]) -> str:
    for k in KIND_ORDER:
        if k in kinds:
            return k
    return kinds[0] if kinds else "other"


# ---------------------------------------------------------------- merging
class _Index:
    """What's on file, for matching: identifiers, and a grid of positions and names for proximity matches."""
    CELL = 0.02  # degrees
    AROUND = 18000  # cells in a full circle

    def __init__(self, s):
        self.s = s
        self.keys = dict(s.query(SiteKey.key, SiteKey.site_id).all())
        self.grid = None
        self.idents = {}  # site id -> its identifiers by database, shared by every grid entry of that site
        self.ids = None

    def _cell(self, lat, lon):
        return int(math.floor(lat / self.CELL)), int(math.floor(lon / self.CELL)) % self.AROUND

    def _near(self, lat, lon):
        """The cells within 2 km: more of them side by side towards the poles, and across the date line."""
        ci, cj = self._cell(lat, lon)
        wide = min(self.AROUND // 2, math.ceil(0.018 / max(math.cos(math.radians(min(90, abs(lat) + self.CELL))), 1e-9) / self.CELL))
        for cell in {(ci + di, (cj + dj) % self.AROUND) for di in (-1, 0, 1) for dj in range(-wide, wide + 1)}:
            yield from self.grid.get(cell, [])

    def _build(self):
        self.grid = {}
        for sid, lat, lon, name, alts, kinds, ext, cat in self.s.query(Site.site_id, Site.lat, Site.lon, Site.name, Site.alt_names,
                                                                        Site.kinds, Site.external_ids, Site.category):
            if lat is not None:
                self.idents[sid] = _idents(ext)
                self.grid.setdefault(self._cell(lat, lon), []).append((sid, lat, lon, [name, *(alts or [])], kinds or [], cat or "site"))

    def add(self, sid, rec):
        if self.grid is not None:
            for ns, ids in _idents(rec["external_ids"]).items():
                self.idents.setdefault(sid, {}).setdefault(ns, set()).update(ids)
            if rec["lat"] is not None:
                self.grid.setdefault(self._cell(rec["lat"], rec["lon"]), []).append(
                    (sid, rec["lat"], rec["lon"], [rec["name"], *rec["alt_names"]], rec["kinds"], rec["category"]))
        for k in rec["keys"]:
            self.keys.setdefault(k, sid)

    def find(self, rec) -> str | None:
        for k in rec["keys"]:
            if k in self.keys:
                return self.keys[k]
        if rec["lat"] is None:
            return None
        if self.grid is None:
            self._build()
        mine = _idents(rec["external_ids"])
        generic = is_generic(rec["name"])
        folded, mark = fold(rec["name"]), which_one(rec["name"])
        best, best_score = None, 0.0
        for sid, lat, lon, names, kinds, cat in self._near(rec["lat"], rec["lon"]):
            if cat != rec["category"]:  # an object found at a site is not the site
                continue
            d = distance_m(rec["lat"], rec["lon"], lat, lon)
            if d > 2000:
                continue
            # Two different records in the same database are two different places.
            theirs = self.idents.get(sid) or {}
            if any(theirs.get(ns) and not (theirs[ns] & ids) for ns, ids in mine.items() if ids):
                continue
            if rec["name"] and not generic and any(n and not is_generic(n) for n in names):
                exact = any(folded == fold(n) for n in names if n)
                # 'Koxtaran 2' is not 'Koxtaran 3', nor is the north dolmen the south one.
                score = 1.0 if exact else max((name_match(rec["name"], n) for n in names if n and which_one(n) == mark), default=0.0)
                if exact or (score >= 0.5 and d <= 300):
                    s = score + (1 if exact else 0) - d / 10000
                    if s > best_score:
                        best, best_score = sid, s
            elif d <= 15 and set(kinds) & set(rec["kinds"]):  # unnamed: only the same kind of monument, a few metres away
                if mark and names[0] and which_one(names[0]) and which_one(names[0]) != mark:  # 'Menhir 1' and 'Menhir 2'
                    continue
                s = 0.5 - d / 100
                if s > best_score:
                    best, best_score = sid, s
        return best


GENERIC = {"dolmen", "dolmens", "menhir", "menhirs", "stone", "stones", "standing", "circle", "circles", "cairn", "cairns", "cist",
           "tomb", "tombs", "grave", "graves", "nuraghe", "nuraghi", "barrow", "tumulus", "megalith", "megalithic", "site", "row",
           "alignment", "chamber", "chambered", "long", "round", "passage", "gallery", "stenhus", "dysse", "rose", "hunebed",
           "grossteingrab", "steingrab", "anta", "mamoa", "cromlech", "allee", "couverte", "unnamed", "monument", "ruin", "ruins",
           "north", "south", "east", "west", "i", "ii", "iii", "iv", "v", "1", "2", "3", "4", "5", "a", "b", "c"}


def is_generic(name: str | None) -> bool:
    """'Dolmen', 'Menhir 2', 'Nuraghe': names that say what a monument is, not which one."""
    t = {w for w in tokens(name) if len(w) > 1 or not w.isascii()}
    return not t or t <= GENERIC


def _idents(ext: dict | None) -> dict:
    ext = ext or {}
    out = {}
    if ext.get("wikidata"):
        out["wd"] = {ext["wikidata"]}
    if ext.get("osm"):
        out["osm"] = set(ext["osm"])
    return out


def _older_research(rec: dict) -> list[dict]:
    """Every version of a researched record the app has shipped before (seed/sites/curated_history.json), tidied like `rec`."""
    path = SEED_DIR / "curated_history.json"
    return _history(path, path.stat().st_mtime_ns).get(_research_id(rec), []) if path.exists() else []


def _research_id(rec: dict) -> str:
    """Four researched objects have no identifier the app can key on (their names hold brackets), so their name stands in."""
    return rec["keys"][0] if rec["keys"] else "name:" + fold(rec["name"])


@lru_cache(maxsize=2)
def _history(path: Path, _changed: int) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for raw in json.loads(path.read_text(encoding="utf-8"))["records"]:
        r = normalise(raw, "curated")
        out.setdefault(_research_id(r), []).append(r)
    return out


def _country_is_theirs(site: Site, earlier: set) -> bool:
    """Whether a person, skill or file filled in the site's country. Their source entries say so under "gave"; ones from the
    first release don't, so there it counts as theirs unless it is a value the app is known to have shipped (`earlier`)."""
    people = [x for x in site.sources or [] if x["origin"] in PEOPLE]
    return any("country" in x.get("gave", ()) for x in people) or (any("gave" not in x for x in people) and site.country not in earlier)


def _shipped_countries(rec: dict) -> set:
    """Countries Wikidata gave this record before they were put right."""
    from app.site_sources import COUNTRY_NAMES, COUNTRY_WAS

    return {COUNTRY_WAS.get(rec["source"]["record"]), *(old for old, now in COUNTRY_NAMES.items() if now == rec["country"])} - {None}


def _apply_research(site: Site, rec: dict, was_curated: bool) -> None:
    """Take the researched fields from `rec`. On a site that people or skills have added to, anything research never said
    (in this list or an older one) is theirs and stays."""
    fields = ("status", "mainstream_date", "alternative_dates", "orientations", "notes", "mainstream_reading", "alternative_readings",
              "found_at")
    new = {f: rec[f] for f in fields}
    new.update({f: rec.get(f) or getattr(site, f) for f in ("material", "held_at", "country")})
    if any(x["origin"] in PEOPLE for x in site.sources or []):
        known = [rec, *_older_research(rec)]
        theirs = lambda f: bool(getattr(site, f)) and all(getattr(site, f) != v[f] for v in known)  # noqa: E731
        for f in ("alternative_dates", "orientations", "alternative_readings"):
            research = [x for v in known for x in v[f]]
            new[f] = rec[f] + [x for x in getattr(site, f) or [] if x not in research]
        for f, beside in (("mainstream_date", "alternative_dates"), ("mainstream_reading", "alternative_readings")):
            if theirs(f):
                if rec[f] and (f != "mainstream_date" or date_mid(rec[f]) is not None):
                    new[beside] = new[beside] + [{**getattr(site, f), "added_by": getattr(site, f).get("added_by") or "user"}]
                else:
                    new[f] = getattr(site, f)
        # An imported or reported site starts as "recorded" or "reported"; on a researched one, someone chose it.
        if theirs("status") and (was_curated or site.status not in ("recorded", "reported")):
            new["status"] = site.status
        if theirs("found_at"):
            new["found_at"] = {**(rec["found_at"] or {}), **{k: v for k, v in site.found_at.items() if v is not None}}
        for f in ("material", "held_at"):
            if theirs(f):
                new[f] = getattr(site, f)
        if site.country and _country_is_theirs(site, {v["country"] for v in known}):
            new["country"] = site.country
        notes = site.notes or ""
        for old in sorted((v["notes"] for v in known), key=len, reverse=True):
            if notes.startswith(old):
                notes = notes[len(old):].strip()
                break
        new["notes"] = "\n\n".join(x for x in (rec["notes"], notes) if x)
    for f, v in new.items():
        setattr(site, f, v)


def _apply(site: Site, rec: dict, now) -> bool:
    """Fold a record into a site. Research fields only change through curated records, people or skills."""
    before = (site.name, site.lat, site.lon, tuple(site.kinds), site.country, len(site.sources), tuple(site.alt_names))
    origin = rec["origin"]
    first = next((x.get("record") for x in site.sources or [] if x["origin"] == origin), None)
    # The record that gave a site its name and position may correct them; another record of the same database may not.
    own = origin == site.coords_from and origin in ("curated", "wikidata", "osm") and first == rec["source"]["record"]
    if rec["lat"] is not None and (site.lat is None or own or RANK[origin] < RANK.get(site.coords_from or "user", 9)):
        if rec["name"] and site.name and fold(site.name) != fold(rec["name"]) and site.name not in site.alt_names:
            site.alt_names = [*site.alt_names, site.name][:20]
        site.name = rec["name"] or site.name
        site.lat, site.lon, site.coords_from = rec["lat"], rec["lon"], origin
    elif not site.name and rec["name"]:
        site.name = rec["name"]
    alts = list(site.alt_names)
    for n in [rec["name"], *rec["alt_names"]]:
        if n and fold(n) != fold(site.name) and n not in alts:
            alts.append(n)
    site.alt_names = alts[:20]
    gave = ["country"] if origin in PEOPLE and rec["country"] and not site.country else []
    if rec["country"] and (not site.country or (own and not site.curated and not _country_is_theirs(site, _shipped_countries(rec)))):
        site.country = rec["country"]
    kinds = list(site.kinds)
    alike = origin == "curated" or rec["category"] == (site.category or "site")  # a row about an object may not say it is one
    for k in rec["kinds"] if alike else []:
        if k not in kinds:
            kinds.append(k)
    if len(kinds) > 1 and "megalith" in kinds:
        kinds.remove("megalith")
    site.kinds, site.kind = kinds, _main_kind(kinds)
    site.megalithic = bool(site.megalithic or (alike and rec["megalithic"])) if origin != "curated" else rec["megalithic"]
    site.periods = list(dict.fromkeys([*site.periods, *rec["periods"]]))[:10]
    site.heritage = list(dict.fromkeys([*site.heritage, *rec["heritage"]]))[:10]
    ext = dict(site.external_ids or {})
    for k, v in rec["external_ids"].items():
        if k == "osm":
            ext["osm"] = list(dict.fromkeys([*(ext.get("osm") or []), *v]))
        elif v and not ext.get(k):
            ext[k] = v
    site.external_ids = ext
    srcs, ref = list(site.sources), rec["source"]
    hit = next((x for x in srcs if x["origin"] == ref["origin"] and x.get("record") == ref["record"]), None)
    stamp = now.isoformat(timespec="seconds")
    if hit:
        hit = dict(hit, last_seen=stamp, url=ref["url"] or hit.get("url"), name=ref.get("name") or hit.get("name", ""),
                   **({"gave": gave} if gave else {}))
        srcs = [hit if (x["origin"] == ref["origin"] and x.get("record") == ref["record"]) else x for x in srcs]
    else:
        srcs.append({**ref, "first_seen": stamp, "last_seen": stamp, **({"gave": gave} if origin in PEOPLE else {})})
    site.sources = srcs
    if not site.material and rec.get("material"):
        site.material = rec["material"]
    if not site.held_at and rec.get("held_at"):
        site.held_at = rec["held_at"]
    if origin == "curated":
        was_curated, site.curated = bool(site.curated), True
        _apply_research(site, rec, was_curated)
    elif origin in ("user", "skill"):
        if site.status in ("recorded", "reported") and rec.get("status"):
            site.status = rec["status"] if not site.curated else site.status
        if rec.get("mainstream_date") and not site.mainstream_date:
            site.mainstream_date = rec["mainstream_date"]
        site.alternative_dates = _union(site.alternative_dates, rec.get("alternative_dates") or [], ("from", "proposed_by"))
        site.alternative_readings = _union(site.alternative_readings or [], rec.get("alternative_readings") or [], ("summary",))
        if rec.get("mainstream_reading") and not site.mainstream_reading:
            site.mainstream_reading = rec["mainstream_reading"]
        if rec.get("found_at") and not site.found_at:
            site.found_at = rec["found_at"]
    else:
        for f in ("mainstream_date", "mainstream_reading", "found_at"):
            if rec.get(f) and not getattr(site, f):
                setattr(site, f, rec[f])
    if origin in PEOPLE:
        site.orientations = _union(site.orientations, rec.get("orientations") or [], ("feature", "azimuth_deg"))
        if rec.get("notes") and rec["notes"] not in (site.notes or ""):
            site.notes = ((site.notes + "\n\n") if site.notes else "") + rec["notes"]
    md = site.mainstream_date or {}
    site.date_from, site.date_to = year_value(md.get("from")), year_value(md.get("to"))
    site.orientation_count = sum(1 for o in site.orientations or [] if o.get("azimuth_deg") is not None)
    site.search_text = _search_text(site)
    after = (site.name, site.lat, site.lon, tuple(site.kinds), site.country, len(site.sources), tuple(site.alt_names))
    changed = before != after or origin in ("curated", "user", "skill")
    if changed:
        site.updated_at = now
    return changed


def _union(old: list, new: list, key: tuple) -> list:
    seen = {tuple(str(x.get(k)) for k in key) for x in old}
    out = list(old)
    for x in new:
        t = tuple(str(x.get(k)) for k in key)
        if t not in seen:
            out.append(x)
            seen.add(t)
    return out


def _new_site(rec: dict, now) -> Site:
    site = Site(site_id=_site_id(rec), category=rec["category"], name=rec["name"], alt_names=[], lat=None, lon=None, coords_from=None, country=None,
                mainstream_reading=None, alternative_readings=[], material=None, found_at=None, held_at=None,
                kinds=[], kind="megalith", megalithic=rec["megalithic"], status=rec.get("status") or "recorded",
                mainstream_date=None, alternative_dates=[], orientations=[], orientation_count=0, periods=[], heritage=[],
                external_ids={}, sources=[], notes="", curated=False, claim_ids=[], anomaly_ids=[],
                created_by=f"{rec['origin']}:{rec['source'].get('name') or rec['source'].get('record') or ''}"[:120],
                first_seen=now, updated_at=now)
    _apply(site, rec, now)
    return site


def merge(s, records: list[dict], source: str, scope: str = "megalithic", params: dict | None = None, origin: str | None = None,
          batch: int = 2000) -> dict:
    """Merge records into the gazetteer and log the run. Bad records are skipped and counted, not fatal."""
    now = _now()
    run = SiteImport(source=source, scope=scope, params=params or {}, status="running", started_at=now)
    s.add(run)
    s.commit()
    idx, added, updated, skipped, errors, total = _Index(s), [], 0, 0, [], 0
    try:
        for start in range(0, len(records), batch):
            chunk = []
            for raw in records[start:start + batch]:
                total += 1
                try:
                    chunk.append(normalise(raw, origin))
                except SiteError as e:
                    skipped += 1
                    if len(errors) < 20:
                        errors.append(str(e))
            ids = sorted({idx.keys[k] for rec in chunk for k in rec["keys"] if k in idx.keys})
            loaded = {}
            for k in range(0, len(ids), 500):
                for site in s.query(Site).filter(Site.site_id.in_(ids[k:k + 500])):
                    loaded[site.site_id] = site
            for rec in chunk:  # matched one at a time: each record may change what the next one matches
                sid = idx.find(rec)
                site = loaded.get(sid) if sid else None
                if site is None and sid:
                    with s.no_autoflush:
                        site = s.get(Site, sid)
                if site is not None:
                    if _apply(site, rec, now):
                        updated += 1
                else:
                    site = _new_site(rec, now)
                    if idx.ids is None:
                        idx.ids = {sid for (sid,) in s.query(Site.site_id)}
                    while site.site_id in idx.ids:
                        site.site_id += "X"
                    idx.ids.add(site.site_id)
                    s.add(site)
                    loaded[site.site_id] = site
                    added.append(site.site_id)
                for k in rec["keys"]:
                    if k not in idx.keys:
                        s.add(SiteKey(key=k, site_id=site.site_id))
                idx.add(site.site_id, rec)
            s.commit()
            s.expunge_all()
            run = s.get(SiteImport, run.id)
        run.status, run.records, run.added, run.updated = "done", total, len(added), updated
        run.new_site_ids = added[:1000]
        run.error = (f"{skipped} records skipped: " + "; ".join(errors)) if skipped else None
    except Exception as e:  # keep what was merged; record the failure
        s.rollback()
        run = s.get(SiteImport, run.id)
        run.status, run.error, run.records, run.added = "failed", str(e)[:2000], total, len(added)
        run.new_site_ids = added[:1000]
        raise
    finally:
        run.finished_at = _now()
        s.commit()
    return import_dict(run)


def import_dict(run: SiteImport) -> dict:
    return {"id": run.id, "source": run.source, "scope": run.scope, "params": run.params, "status": run.status,
            "records": run.records, "added": run.added, "updated": run.updated, "new_site_ids": run.new_site_ids[:200],
            "error": run.error, "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None}


# ---------------------------------------------------------------- seeding
SEED_FILES = [("curated.json", "curated"), ("wikidata_megalithic.json", "wikidata"), ("osm_megalithic.json", "osm"),
              ("wikidata_objects.json", "wikidata")]
# Each refreshable source: the shipped snapshot it replaces and the origin its records carry.
REFRESH_SOURCES = {"wikidata": ("wikidata_megalithic.json", "wikidata"), "osm": ("osm_megalithic.json", "osm"),
                   "wikidata_objects": ("wikidata_objects.json", "wikidata")}


def seed_sites(s, mode: str = "full") -> list[dict]:
    """Merge the site files shipped with the app, once per version of each file."""
    rebuild_search_text(s)
    drop_category_pages(s)
    if mode == "none":
        return []
    runs = []
    for fname, origin in SEED_FILES:
        if mode == "curated" and origin != "curated":
            continue
        path = SEED_DIR / fname
        if not path.exists():
            continue
        raw = path.read_bytes()
        sha = hashlib.sha1(raw).hexdigest()[:16]
        done = s.query(SiteImport).filter_by(source=f"seed:{fname}", status="done").all()
        if any((r.params or {}).get("sha") == sha for r in done):
            continue
        data = json.loads(raw)
        runs.append(merge(s, data["records"], source=f"seed:{fname}", scope=data.get("scope", "megalithic"),
                          params={"sha": sha, "fetched": data.get("fetched"), "license": data.get("license")}, origin=origin))
    if runs:
        link_records(s)
    return runs


SEARCH_TEXT_VERSION = "index:2"  # raise it when fold() or _search_text() changes


def rebuild_search_text(s) -> int:
    """Rework the stored search words of every site once after the rules for them change. Touches nothing else."""
    if s.query(SiteImport.id).filter_by(source=SEARCH_TEXT_VERSION).first():
        return 0
    now, cols = _now(), (Site.site_id, Site.name, Site.alt_names, Site.country, Site.kinds, Site.material, Site.held_at, Site.found_at)
    stale = [{"site_id": x.site_id, "search_text": text} for x in s.query(*cols, Site.search_text) if (text := _search_text(x)) != x.search_text]
    s.bulk_update_mappings(Site, stale)
    s.add(SiteImport(source=SEARCH_TEXT_VERSION, scope="index", status="done", updated=len(stale), started_at=now, finished_at=_now()))
    s.commit()
    return len(stale)


def drop_category_pages(s) -> int:
    """Take out the Wikidata pages about categories that the first release listed as monuments, unless a person, a skill or
    another database has added to them."""
    gone = [x for x in s.query(Site).filter(Site.name.startswith("Category:"), Site.curated.is_(False))
            if {y["origin"] for y in x.sources or []} == {"wikidata"} and not x.claim_ids and not x.anomaly_ids
            and not s.query(Analysis.id).filter_by(site_id=x.site_id).first()]
    for x in gone:
        s.query(SiteKey).filter_by(site_id=x.site_id).delete()
        s.delete(x)
    s.commit()
    return len(gone)


def _link_names(site: Site) -> list[str]:
    """A site's names plus their heads: 'Great Pyramid of Giza' -> 'Great Pyramid', 'Karnak: Temple of Amun-Re' -> 'Karnak'."""
    out = []
    for n in [site.name, *site.alt_names]:
        out.append(n)
        head = re.split(r"\s*[(:,]\s*|\s+and\s+", n)[0].strip()
        out.append(head)
        m = re.match(r"^(.+?)\s+of\s+\S+$", head)
        if m and len(m.group(1).split()) >= 2:
            out.append(m.group(1))
    return list(dict.fromkeys(x for x in out if x))


def link_records(s) -> int:
    """Link researched sites to the claims and anomalies that name them (whole words, case-insensitive)."""
    claims = [(c.claim_id, c.text) for c in s.query(Claim.claim_id, Claim.text)]
    anomalies = [(a.anomaly_id, f"{a.title} {a.observation}") for a in s.query(Anomaly.anomaly_id, Anomaly.title, Anomaly.observation)]
    anomaly_claims = {a.anomaly_id: set(a.claim_ids or []) for a in s.query(Anomaly.anomaly_id, Anomaly.claim_ids)}
    n = 0
    for site in s.query(Site).filter(Site.curated.is_(True)):
        names = [x for x in _link_names(site) if len(x) >= 5 and not is_generic(x)]
        pats = [re.compile(r"\b" + re.escape(x) + r"\b", re.I) for x in names]
        cids = sorted({cid for cid, t in claims if any(p.search(t) for p in pats)} | set(site.claim_ids or []))
        aids = sorted({aid for aid, t in anomalies if any(p.search(t) for p in pats)} | set(site.anomaly_ids or [])
                      | {aid for aid, cl in anomaly_claims.items() if cl & set(cids)})
        if cids != (site.claim_ids or []) or aids != (site.anomaly_ids or []):
            site.claim_ids, site.anomaly_ids = cids, aids
            n += 1
    s.commit()
    return n


# ---------------------------------------------------------------- reading
def summary(site: Site) -> dict:
    return {"site_id": site.site_id, "category": site.category or "site", "name": site.name or KINDS.get(site.kind, "Site"),
            "unnamed": not site.name, "material": site.material, "held_at": site.held_at,
            "readings": len(site.alternative_readings or []),
            "lat": site.lat, "lon": site.lon, "country": site.country, "kind": site.kind, "kind_label": KINDS.get(site.kind, site.kind),
            "kinds": site.kinds, "megalithic": site.megalithic, "status": site.status, "curated": site.curated,
            "date_from": site.date_from, "date_to": site.date_to, "orientations": site.orientation_count,
            "alternatives": len(site.alternative_dates or []), "origins": sorted({x["origin"] for x in site.sources or []}),
            "first_seen": site.first_seen.isoformat() if site.first_seen else None}


def detail(site: Site) -> dict:
    out = summary(site)

    def label(d):
        if not d:
            return d
        a, b = year_value(d.get("from")), year_value(d.get("to"))
        span = f"Before {date_label(b)}" if a is None and b is not None else " to ".join(date_label(y) for y in (a, b) if y is not None)
        return {**d, "label": span or None, "from_year": a, "to_year": b}

    out.update({"alt_names": site.alt_names, "periods": site.periods, "heritage": site.heritage, "external_ids": site.external_ids,
                "mainstream_date": label(site.mainstream_date), "alternative_dates": [label(d) for d in site.alternative_dates or []],
                "orientation_list": site.orientations or [], "notes": site.notes, "sources": site.sources, "coords_from": site.coords_from,
                "claim_ids": site.claim_ids or [], "anomaly_ids": site.anomaly_ids or [], "status_text": STATUSES.get(site.status, ""),
                "kind_labels": [KINDS.get(k, k) for k in site.kinds],
                "mainstream_reading": site.mainstream_reading, "alternative_readings": site.alternative_readings or [],
                "found_at": site.found_at, "category_label": CATEGORIES.get(site.category or "site"),
                "updated_at": site.updated_at.isoformat() if site.updated_at else None, "created_by": site.created_by,
                "links": _links(site)})
    return out


def _links(site: Site) -> list[dict]:
    ext, out = site.external_ids or {}, []
    if ext.get("wikidata"):
        out.append({"label": "Wikidata", "url": f"https://www.wikidata.org/wiki/{ext['wikidata']}"})
    if ext.get("enwiki"):
        out.append({"label": "Wikipedia", "url": "https://en.wikipedia.org/wiki/" + str(ext["enwiki"]).replace(" ", "_")})
    for o in (ext.get("osm") or [])[:3]:
        kind = {"n": "node", "w": "way", "r": "relation"}.get(o[:1])
        if kind:
            out.append({"label": "OpenStreetMap", "url": f"https://www.openstreetmap.org/{kind}/{o[1:]}"})
    if site.lat is not None:
        out.append({"label": "Map", "url": f"https://www.openstreetmap.org/?mlat={site.lat}&mlon={site.lon}#map=17/{site.lat}/{site.lon}"})
    return out


def _filtered(s, q=None, kind=None, country=None, status=None, curated=None, megalithic=None, oriented=None, new_since=None,
              date_from=None, date_to=None, category=None):
    query = s.query(Site)
    if category:
        query = query.filter(Site.category == category)
    if q and q.strip():
        words = fold(q).split()[:6]
        if not words:  # nothing but punctuation: no name matches it
            query = query.filter(false())
        for w in words:
            query = query.filter(Site.search_text.like(f"%{w}%"))
    if kind:
        query = query.filter(Site.kind == kind)
    if country:
        # 'United Kingdom' takes in 'United Kingdom (Scotland)'
        query = query.filter(or_(Site.country == country, Site.country.startswith(f"{country} (", autoescape=True)))
    if status:
        query = query.filter(Site.status == status)
    if curated is not None:
        query = query.filter(Site.curated.is_(bool(curated)))
    if megalithic is not None:
        query = query.filter(Site.megalithic.is_(bool(megalithic)))
    if oriented:
        query = query.filter(Site.orientation_count > 0)
    if new_since is not None:
        query = query.filter(Site.first_seen >= new_since)
    if date_from is not None:
        query = query.filter(func.coalesce(Site.date_to, Site.date_from) >= date_from)
    if date_to is not None:
        query = query.filter(func.coalesce(Site.date_from, Site.date_to) <= date_to)
    return query


def search(s, limit: int = 50, offset: int = 0, **filters) -> dict:
    query = _filtered(s, **filters)
    total = query.count()
    rows = (query.order_by(Site.curated.desc(), (Site.name == "").asc(), Site.orientation_count.desc(), Site.name.asc())
            .offset(offset).limit(limit).all())
    return {"total": total, "offset": offset, "sites": [summary(x) for x in rows]}


def points(s, **filters) -> dict:
    """Compact positions for the map: parallel arrays, so tens of thousands of sites stay small."""
    query = _filtered(s, **filters).with_entities(Site.site_id, Site.lat, Site.lon, Site.kind, Site.curated, Site.status,
                                                  Site.orientation_count, Site.name, Site.category).filter(Site.lat.isnot(None))
    kinds = list(KINDS)
    out = {"kinds": kinds, "id": [], "name": [], "lat": [], "lon": [], "k": [], "f": []}
    for sid, lat, lon, kind, cur, status, ori, name, cat in query:
        out["id"].append(sid)
        out["name"].append(name or "")
        out["lat"].append(round(lat, 4))
        out["lon"].append(round(lon, 4))
        out["k"].append(kinds.index(kind) if kind in KINDS else len(kinds) - 1)
        out["f"].append((1 if cur else 0) | (2 if status.startswith("contested") or status == "forgery" else 0) | (4 if ori else 0)
                        | (8 if status == "reported" else 0) | (32 if cat == "object" else 0))
    return out


def facets(s) -> dict:
    # count(*) is answered from each column's index alone; count(site_id) reads every row of the table.
    total = s.query(func.count()).select_from(Site).scalar()
    by = lambda col: dict(s.query(col, func.count()).group_by(col).order_by(func.count().desc()).all())  # noqa: E731
    countries = Counter()
    for c, n in s.query(Site.country, func.count()).filter(Site.country.isnot(None)).group_by(Site.country):
        countries[c.split(" (")[0]] += n  # counted the way the country filter reads them
    return {"total": total, "megalithic": s.query(func.count()).select_from(Site).filter(Site.megalithic.is_(True)).scalar(),
            "categories": by(Site.category), "category_labels": CATEGORIES,
            "objects_curated": s.query(func.count()).select_from(Site).filter(Site.curated.is_(True), Site.category == "object").scalar(),
            "curated": s.query(func.count()).select_from(Site).filter(Site.curated.is_(True)).scalar(),
            "oriented": s.query(func.count()).select_from(Site).filter(Site.orientation_count > 0).scalar(),
            "kinds": {k: v for k, v in by(Site.kind).items() if k}, "statuses": by(Site.status),
            "countries": [{"name": c, "sites": n} for c, n in countries.most_common(80)], "kind_labels": KINDS, "status_text": STATUSES}


def imports(s, limit: int = 20) -> list[dict]:
    return [import_dict(r) for r in s.query(SiteImport).filter(~SiteImport.source.like("index:%")).order_by(SiteImport.id.desc()).limit(limit)]


def last_refresh(s, source: str) -> datetime | None:
    r = s.query(SiteImport).filter_by(source=source, status="done").order_by(SiteImport.id.desc()).first()
    if r is None or r.finished_at is None:
        return None
    return r.finished_at if r.finished_at.tzinfo else r.finished_at.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- what does it face?
def _rise_az(dec, lat, h):
    phi, hr = math.radians(lat), math.radians(h)
    d = np.radians(np.asarray(dec, dtype=float))
    c = (np.sin(d) - math.sin(phi) * math.sin(hr)) / (math.cos(phi) * math.cos(hr))
    with np.errstate(invalid="ignore"):
        return np.where(np.abs(c) <= 1, np.degrees(np.arccos(np.clip(c, -1, 1))), np.nan)


def _diff(a, b):
    return (a - b + 180) % 360 - 180


def sun_moon_events(lat: float, year: float, horizon_alt: float = 0.0) -> list[dict]:
    """Rising and setting azimuths of the Sun at the solstices and equinoxes and of the Moon at its standstills."""
    from app import sky

    eps = float(sky.obliquity(year))
    refr = float(sky.bennett_refraction(horizon_alt))
    h_sun = horizon_alt - refr - sky.SUN_SEMIDIAMETER
    h_moon = horizon_alt - refr + MOON_PARALLAX
    rows = [("Sun", "June solstice", eps, h_sun), ("Sun", "equinox", 0.0, h_sun), ("Sun", "December solstice", -eps, h_sun),
            ("Moon", "northern major standstill", eps + MOON_INCLINATION, h_moon),
            ("Moon", "northern minor standstill", eps - MOON_INCLINATION, h_moon),
            ("Moon", "southern minor standstill", -(eps - MOON_INCLINATION), h_moon),
            ("Moon", "southern major standstill", -(eps + MOON_INCLINATION), h_moon)]
    out = []
    for body, event, dec, h in rows:
        az = float(_rise_az([dec], lat, h)[0])
        if math.isnan(az):
            continue
        out.append({"body": body, "event": f"{event} rising", "dec": round(dec, 3), "azimuth": round(az, 2)})
        out.append({"body": body, "event": f"{event} setting", "dec": round(dec, 3), "azimuth": round(360 - az, 2)})
    return out


def pole_star(lat: float, year: float) -> dict | None:
    """The bright star (magnitude 4 or brighter at the date) nearest the north celestial pole, out of the full star list."""
    from app import sky

    return sky.nearest_pole(year, 4.0)


def _chance(there, back, tolerance: float) -> float:
    """How often a randomly oriented axis, read both ways, comes within the tolerance of one of these azimuths:
    `there` for the end that was measured, `back` for the other end."""
    grid = np.arange(0, 360, 0.1)
    hit = np.zeros(len(grid), bool)
    for g, az in ((grid, there), ((grid + 180) % 360, back)):
        hit |= (np.abs(_diff(g[:, None], np.array(az)[None, :])) <= tolerance).any(axis=1)
    return round(float(hit.mean()), 3)


def orientation_check(site: Site, tolerance: float = 1.0, extra_years: list[float] | None = None) -> dict:
    """For every published orientation: which Sun, Moon and bright-star events lay along it, at the mainstream date,
    at each alternative date, and today; with how often a randomly oriented axis would hit a Sun or Moon event."""
    from app import sky

    if site.lat is None:
        raise SiteError("This site has no position yet, so its sky can't be computed.")
    lat = site.lat
    if not -89 <= lat <= 89:
        raise SiteError("The sky engine works between latitudes 89° south and 89° north.")
    dates = []
    mid = date_mid(site.mainstream_date)
    if mid is not None:
        dates.append({"year": mid, "label": "Mainstream date", "who": ""})
    for d in site.alternative_dates or []:
        m = date_mid(d)
        if m is not None and all(abs(m - x["year"]) > 50 for x in dates):
            dates.append({"year": m, "label": "Alternative date", "who": d.get("proposed_by") or ""})
    for y in extra_years or []:
        dates.append({"year": int(y), "label": "Asked for", "who": ""})
    dates.append({"year": 2000, "label": "Today", "who": ""})
    dates = [d for d in dates if sky.MIN_YEAR <= d["year"] <= sky.MAX_YEAR][:8]
    axes = [o for o in site.orientations or [] if o.get("azimuth_deg") is not None]
    results = []
    for o in axes:
        published = o.get("horizon_altitude_deg") or 0.0
        chance = _chance(*([e["azimuth"] for e in sun_moon_events(lat, dates[0]["year"], h)] for h in (published, 0.0)), tolerance) if dates else None
        for direction, way, hz in ((o["azimuth_deg"], "as published", published), (round((o["azimuth_deg"] + 180) % 360, 3), "the opposite way", 0.0)):
            per_date = []
            meridian = "north" if abs(_diff(direction, 0)) <= 15 else "south" if abs(_diff(direction, 180)) <= 15 else None
            for d in dates:
                y = d["year"]
                ev = sun_moon_events(lat, y, hz)
                hits = [dict(e, off_by=round(_diff(e["azimuth"], direction), 2)) for e in ev if abs(_diff(e["azimuth"], direction)) <= tolerance]
                near = min(ev, key=lambda e: abs(_diff(e["azimuth"], direction))) if ev else None
                nearest = dict(near, off_by=round(_diff(near["azimuth"], direction), 2)) if near else None
                rising = direction <= 180
                star_az = direction if rising else 360 - direction
                try:
                    stars = sky.matches(lat, y, "rising_azimuth", star_az, tolerance, "south", hz, max_vmag=2.0, catalogue="full")
                except sky.SkyError:
                    stars = []
                stars = [{"name": x["name"], "vmag": x.get("vmag_then", x.get("vmag")), "event": "rising" if rising else "setting",
                          "off_by": x["off_by"] if rising else -x["off_by"]} for x in stars[:8]]
                extra = {}
                if meridian:
                    extra["meridian"] = meridian
                    if meridian == "north" and lat > 0:
                        extra["pole_star"] = pole_star(lat, y)
                per_date.append({**d, **extra, "year_label": sky.year_label(y), "sun_moon": hits, "nearest": nearest, "stars": stars,
                                 "stars_considered": sky.stars_considered(y, 2.0, "full"),
                                 "earth_model": sky.earth_model(y) if sky.is_deep(y) else None})
            results.append({"feature": o.get("feature"), "azimuth": direction, "way": way, "claimed_target": o.get("claimed_target"),
                            "source": o.get("source"), "horizon_deg": hz, "chance_sun_moon": chance, "dates": per_date})
    flat = stars_chance = None
    if axes and dates:
        ev = [e["azimuth"] for e in sun_moon_events(lat, dates[0]["year"])]
        rises = [m["value"] for m in sky.matches(lat, dates[0]["year"], "rising_azimuth", 90.0, 90.0, max_vmag=2.0, catalogue="full")]
        rises += [360 - a for a in rises]
        flat, stars_chance = _chance(ev, ev, tolerance), _chance(rises, rises, tolerance)
    return {"site_id": site.site_id, "name": site.name, "lat": lat, "tolerance": tolerance, "dates": dates, "axes": results,
            "chance_sun_moon": flat, "chance_stars": stars_chance,
            "notes": ["Azimuths are degrees east of true north, for a flat horizon unless the orientation gives one, with refraction. "
                      "A real horizon a degree or two high moves a solstice sunrise by a degree or more, so check 'nearest' too. "
                      "The other end of an axis is worked out for a flat horizon, since a published horizon height belongs to one end only.",
                      "Sun azimuths are for the first or last gleam of its upper edge; Moon azimuths for its centre, corrected for parallax.",
                      "Each axis is read both ways, since a published bearing doesn't always say which end faces the event.",
                      "An axis within 15° of true north or south points along the meridian, where nothing rises or sets; for a north-facing "
                      "axis the bright star nearest the celestial pole at each date is given instead.",
                      "chance_sun_moon is how often a randomly oriented axis, read both ways, would come within the tolerance of one of "
                      "these Sun or Moon directions at this latitude, on a flat horizon; each axis carries its own figure for its own horizon. "
                      "chance_stars is the same for stars to magnitude 2. A high figure means a match says little on its own."]}


# ---------------------------------------------------------------- people, skills and refreshes
def find_site(s, name: str | None, qid: str | None = None) -> dict | None:
    """The atlas record a skill means by a name or a Wikidata id: the id first, then an exact name or alternative name,
    researched records before imported ones. None when nothing matches exactly; a near match isn't guessed."""
    if qid and re.match(r"^Q\d+$", str(qid)):
        k = s.get(SiteKey, f"wd:{qid}")
        site = s.get(Site, k.site_id) if k else None
        if site:
            return {"site_id": site.site_id, "name": site.name, "lat": site.lat, "lon": site.lon}
    target = fold(name)
    if len(target) < (3 if target.isascii() else 2):
        return None
    q = s.query(Site)
    for w in target.split()[:6]:
        q = q.filter(Site.search_text.like(f"%{w}%"))
    best = None
    for site in q.order_by(Site.curated.desc(), Site.orientation_count.desc()).limit(200):
        if fold(site.name) == target or any(fold(a) == target for a in site.alt_names or []):
            best = site
            break
    return {"site_id": best.site_id, "name": best.name, "lat": best.lat, "lon": best.lon} if best else None


def add_site(s, rec: dict, origin: str = "user") -> tuple[dict, bool]:
    """Add one site from a person or a skill. If it matches a site on file, the details are added to that site instead."""
    if origin not in ("user", "skill"):
        raise SiteError("Origin must be user or skill.")
    rec = dict(rec)
    rec.setdefault("source", {})
    rec["source"] = {**rec["source"], "origin": origin}
    norm = normalise(rec, origin)
    if not norm["name"]:
        raise SiteError("Give the site a name.")
    existing = _Index(s).find(norm)
    if not norm["keys"]:
        norm["keys"] = [f"{origin}:" + hashlib.sha1(f"{fold(norm['name'])}|{norm['lat']}|{norm['lon']}".encode()).hexdigest()[:12]]
    merge(s, [norm], source=origin, scope="single", params={"name": norm["name"]}, origin=origin)
    sid = existing or s.query(SiteKey.site_id).filter(SiteKey.key == norm["keys"][0]).scalar()
    return detail(s.get(Site, sid)), bool(existing)


def add_to_site(s, site: Site, body: dict, origin: str = "user") -> dict:
    """Add orientations, alternative dates, a mainstream date, a status or notes to a site, from a person or a skill."""
    rec = {"name": site.name, "category": site.category or "site", "lat": site.lat, "lon": site.lon, "kinds": site.kinds,
           "megalithic": site.megalithic, "status": body.get("status"), "mainstream_date": body.get("mainstream_date"),
           "mainstream_reading": body.get("mainstream_reading"), "alternative_readings": body.get("alternative_readings") or [],
           "found_at": body.get("found_at"), "material": body.get("material"), "held_at": body.get("held_at"),
           "alternative_dates": body.get("alternative_dates") or [], "orientations": body.get("orientations") or [],
           "notes": body.get("notes") or "", "keys": [], "source": {"origin": origin, "record": body.get("added_by") or origin,
                                                                   "url": (body.get("source") or {}).get("url") or ""}}
    if site.lat is None:
        rec["lat"] = rec["lon"] = None
    norm = normalise({**rec, "lat": site.lat if site.lat is not None else 0.001, "lon": site.lon if site.lon is not None else 0.001}, origin)
    if site.lat is None:
        norm["lat"] = norm["lon"] = None
    if body.get("status") is None:
        norm.pop("status", None)
    for o in norm["orientations"]:
        o["added_by"] = body.get("added_by") or origin
    for d in norm["alternative_dates"] + norm["alternative_readings"]:
        d.setdefault("added_by", body.get("added_by") or origin)
    if body.get("mainstream_date") and site.mainstream_date and not site.curated:
        site.mainstream_date = None  # a person's correction replaces an imported date; researched dates stay
    _apply(site, norm, _now())
    if body.get("status") and site.curated:
        site.status = body["status"]  # a deliberate status change is allowed on researched sites too
    s.commit()
    return detail(site)


def refresh(session_factory, source: str, scope: str = "megalithic", country_qid: str | None = None, bbox=None, email: str = "") -> dict:
    """Fetch a public database now and merge it. Runs in a worker thread; returns the run record."""
    from app import site_sources as src

    params, started = {k: v for k, v in {"country": country_qid, "bbox": bbox}.items() if v}, _now()
    try:
        if source == "wikidata":
            records = src.wikidata_records(scope, country_qid)
        elif source == "osm":
            records = src.osm_records(scope, tuple(bbox) if bbox else None)
        elif source == "wikidata_objects":
            records, scope = src.wikidata_object_records(), "objects"
        else:
            raise SiteError("Source must be wikidata, osm or wikidata_objects.")
    except src.FetchError as e:  # noted, so that the next automatic try waits (see due_for_refresh)
        with session_factory() as s:
            s.add(SiteImport(source=f"refresh:{source}", scope=scope, params={**params, "retry_after": e.retry_after}, status="failed",
                             error=str(e)[:2000], started_at=started, finished_at=_now()))
            s.commit()
        raise
    with session_factory() as s:
        return merge(s, records, source=f"refresh:{source}", scope=scope, params=params, origin=REFRESH_SOURCES[source][1])


def due_for_refresh(s, source: str, days: int) -> bool:
    """True when neither a refresh nor the shipped snapshot of this source is younger than `days`, and the last try didn't fail
    within a day (or however long the database asked us to stay away)."""
    if days <= 0:
        return False
    failed = s.query(SiteImport).filter_by(source=f"refresh:{source}", status="failed").order_by(SiteImport.id.desc()).first()
    if failed and failed.finished_at:
        at = failed.finished_at if failed.finished_at.tzinfo else failed.finished_at.replace(tzinfo=timezone.utc)
        if (_now() - at).total_seconds() < max(86400, (failed.params or {}).get("retry_after") or 0):
            return False
    times = []
    last = last_refresh(s, f"refresh:{source}")
    if last:
        times.append(last)
    seed_file = REFRESH_SOURCES.get(source, (f"{source}_megalithic.json",))[0]
    for r in s.query(SiteImport).filter(SiteImport.source == f"seed:{seed_file}", SiteImport.status == "done"):
        f = (r.params or {}).get("fetched")
        if f:
            try:
                times.append(datetime.fromisoformat(f).replace(tzinfo=timezone.utc))
            except ValueError:
                pass
    if not times:
        return True
    return (_now() - max(times)).days >= days


# Only what an export shows: loading whole records means decoding 14 JSON fields for each of 20,000 sites.
EXPORT_COLUMNS = (Site.site_id, Site.category, Site.name, Site.lat, Site.lon, Site.country, Site.material, Site.held_at, Site.kind,
                  Site.kinds, Site.megalithic, Site.status, Site.mainstream_date, Site.alternative_dates, Site.orientation_count,
                  Site.external_ids, Site.sources, Site.curated)


OSM_CREDIT = "ODbL-1.0, © OpenStreetMap contributors, https://www.openstreetmap.org/copyright"
# For the head of an export that holds records from every source.
EXPORT_ATTRIBUTION = (f"OpenStreetMap records: {OSM_CREDIT}. Wikidata records: CC0-1.0, https://www.wikidata.org. "
                      "Each record's 'licence' says which apply to it.")


def _licence(sources: list[dict]) -> str:
    """The terms of every source a record draws on, for people who pass an export along."""
    texts = [OSM_CREDIT if x["origin"] == "osm" else f"{x.get('license') or LICENSES.get(x['origin'], '')}"
             + (" (Wikidata)" if x["origin"] == "wikidata" else "") for x in sorted(sources, key=lambda x: x["origin"])]
    return " | ".join(dict.fromkeys(t for t in texts if t))


def export_rows(s, **filters):
    q = _filtered(s, **filters).order_by(Site.site_id).with_entities(*EXPORT_COLUMNS)
    for site in q.yield_per(2000):
        md = site.mainstream_date or {}
        yield {"site_id": site.site_id, "category": site.category or "site", "name": site.name, "lat": site.lat, "lon": site.lon,
               "country": site.country or "", "material": site.material or "", "held_at": site.held_at or "",
               "kind": site.kind, "kinds": ";".join(site.kinds), "megalithic": site.megalithic, "status": site.status,
               "mainstream_from": md.get("from") or "", "mainstream_to": md.get("to") or "",
               "alternative_dates": len(site.alternative_dates or []), "orientations": site.orientation_count,
               "wikidata": (site.external_ids or {}).get("wikidata") or "", "osm": ";".join((site.external_ids or {}).get("osm") or []),
               "sources": ";".join(sorted({x["origin"] for x in site.sources or []})), "curated": site.curated,
               "licence": _licence(site.sources or [])}
