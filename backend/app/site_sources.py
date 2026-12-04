"""Where sites come from: Wikidata, OpenStreetMap, files people bring, and new research worth checking.

Each fetcher returns records in the gazetteer's shape (see app.sites.normalise). Network access is only used when an
import or refresh is asked for; the app ships with a snapshot of both public databases in seed/sites/.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import httpx

UA = "TruthDecoder/1.0 (site gazetteer; https://github.com/)"
SPARQL_ENDPOINTS = ["https://qlever.dev/api/wikidata", "https://query.wikidata.org/sparql"]
OVERPASS_ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                      "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX schema: <http://schema.org/>
"""
# Wikidata classes whose instances (and instances of their subclasses) count as megalithic monuments.
MEGALITHIC_ROOTS = {
    "Q164240": "megalith", "Q10521078": "megalithic tomb", "Q101659": "dolmen", "Q1426772": "passage grave",
    "Q1428504": "gallery grave", "Q448998": "wedge tomb", "Q2794629": "portal tomb", "Q1523627": "giants' grave",
    "Q585490": "chambered cairn", "Q935773": "cromlech", "Q53336805": "megalithic site", "Q1234523": "naveta",
    "Q1234547": "talaiot", "Q20350": "moai",
}
ARCHAEOLOGICAL_ROOT = "Q839954"
# Wikidata class labels -> the gazetteer's kinds, and whether the class is megalithic.
CLASS_KINDS = {
    "dolmen": "dolmen", "great dolmen": "dolmen", "rectangular dolmen": "dolmen", "transepted dolmen": "dolmen",
    "christianized dolmen": "dolmen", "anta": "dolmen", "pseudo-dolmen": "dolmen", "paradolmen": "dolmen", "stone table": "dolmen",
    "menhir": "menhir", "standing stone": "menhir", "statue menhir": "menhir", "christianized menhir": "menhir", "lec'h": "menhir",
    "holed stone": "menhir", "vishap": "stele", "deer stone": "stele", "stele": "stele",
    "stone circle": "stone_circle", "cromlech": "stone_circle", "recumbent stone circle": "stone_circle",
    "four-poster stone circle": "stone_circle", "four poster stone circle": "stone_circle", "stone row": "stone_row",
    "passage grave": "passage_tomb", "irish passage tomb": "passage_tomb", "cruciform passage grave": "passage_tomb",
    "entrance grave": "passage_tomb", "gallery grave": "gallery_grave", "gallery grave with side entrance": "gallery_grave",
    "court cairn": "court_tomb", "court tomb": "court_tomb", "wedge tomb": "wedge_tomb", "portal tomb": "portal_tomb",
    "megalithic tomb": "chamber_tomb", "chamber tomb": "chamber_tomb", "giants' grave": "chamber_tomb", "clyde tomb": "chamber_tomb",
    "cotswold–severn group": "chamber_tomb", "tombe en blocs": "chamber_tomb", "mamoa": "cairn", "specchia": "cairn",
    "boulder burial": "chamber_tomb", "chambered cairn": "cairn", "clava cairn": "cairn", "cairn": "cairn",
    "long barrow": "chamber_tomb", "chambered long barrow": "chamber_tomb", "unchambered long barrow": "earthwork",
    "cist": "cist", "nuraghe": "nuraghe", "protonuraghe": "nuraghe", "taula": "taula", "naveta": "naveta", "protonaveta": "naveta",
    "talaiot": "talaiot", "trilithon": "trilithon", "stone ship": "ship_setting", "moai": "statue",
    "cup and ring mark": "rock_art", "troy town": "labyrinth", "megalith": "megalith", "megalithic site": "megalith",
    "henge": "henge",
}
NOT_MEGALITHIC = {"rock_art", "labyrinth", "earthwork", "archaeological_site"}
SKIP_CLASSES = {"gorsedd stones"}  # modern Eisteddfod circles, not ancient
OSM_KINDS = {
    "dolmen": "dolmen", "menhir": "menhir", "standing_stone": "menhir", "stone_circle": "stone_circle", "alignment": "stone_row",
    "stone_row": "stone_row", "passage_grave": "passage_tomb", "chamber": "chamber_tomb", "chamber_tomb": "chamber_tomb",
    "gallery_grave": "gallery_grave", "allee_couverte": "gallery_grave", "cist": "cist", "tumulus": "cairn", "cairn": "cairn",
    "long_barrow": "chamber_tomb", "wedge_tomb": "wedge_tomb", "court_tomb": "court_tomb", "portal_tomb": "portal_tomb",
    "nuraghe": "nuraghe", "taula": "taula", "naveta": "naveta", "talaiot": "talaiot", "grave_field": "chamber_tomb",
    "ship_setting": "ship_setting", "stone_ship": "ship_setting", "statue": "statue", "stele": "stele", "henge": "henge",
}


class FetchError(RuntimeError):
    """A public database couldn't be reached or refused the request; the message says which and what to try."""


# ---------------------------------------------------------------- Wikidata
def _sparql(query: str, endpoints=None, timeout: float = 300.0, client=None) -> list[dict]:
    errors = []
    for ep in endpoints or SPARQL_ENDPOINTS:
        for attempt in range(3):
            try:
                c = client or httpx.Client(timeout=timeout, headers={"User-Agent": UA})
                r = c.post(ep, data={"query": PREFIXES + query}, headers={"Accept": "application/sparql-results+json", "User-Agent": UA})
                if r.status_code in (429, 502, 503, 504):
                    errors.append(f"{ep}: HTTP {r.status_code}")
                    time.sleep(min(60, 10 * (attempt + 1)))
                    continue
                r.raise_for_status()
                return [{k: v["value"] for k, v in b.items()} for b in r.json()["results"]["bindings"]]
            except (httpx.HTTPError, ValueError, KeyError) as e:
                errors.append(f"{ep}: {e}")
                break
    raise FetchError("Wikidata couldn't be reached: " + "; ".join(errors[-4:]))


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _wkt(v: str):
    m = re.match(r"^\s*(?:<[^>]+>\s*)?POINT\s*\(\s*(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)\s*\)", v or "", re.I)
    return (float(m.group(2)), float(m.group(1))) if m else (None, None)


def wikidata_records(scope: str = "megalithic", country_qid: str | None = None, endpoints=None, client=None, pause: float = 3.0) -> list[dict]:
    """Every Wikidata item with coordinates in the scope: 'megalithic' (all megalith classes) or 'archaeological'
    (every archaeological site; give country_qid to keep it to one country)."""
    if scope == "megalithic":
        roots = " ".join(f"wd:{q}" for q in MEGALITHIC_ROOTS)
    elif scope == "archaeological":
        roots = f"wd:{ARCHAEOLOGICAL_ROOT}"
    else:
        raise FetchError("Scope must be 'megalithic' or 'archaeological'.")
    if country_qid and not re.match(r"^Q\d+$", country_qid):
        raise FetchError("A country is given by its Wikidata id, such as Q142 for France.")
    where = (f"VALUES ?root {{ {roots} }} ?cls wdt:P279* ?root . ?item wdt:P31 ?cls . ?item wdt:P625 ?coord ."
             + (f" ?item wdt:P17 wd:{country_qid} ." if country_qid else ""))
    run = lambda q: _sparql(q, endpoints, client=client)  # noqa: E731
    base = run(f'SELECT DISTINCT ?item ?coord ?label WHERE {{ {where} OPTIONAL {{ ?item rdfs:label ?label FILTER(LANG(?label)="en") }} }}')
    time.sleep(pause)
    cls = run(f'SELECT DISTINCT ?item ?cl WHERE {{ {where} ?cls rdfs:label ?cl FILTER(LANG(?cl)="en") }}')
    time.sleep(pause)
    country = run(f'SELECT DISTINCT ?item ?country WHERE {{ {where} ?item wdt:P17 ?k . ?k rdfs:label ?country FILTER(LANG(?country)="en") }}')
    time.sleep(pause)
    wp = run(f'SELECT DISTINCT ?item ?wp WHERE {{ {where} ?wp schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }}')
    time.sleep(pause)
    other = run(f'SELECT ?item (SAMPLE(?l) AS ?label) WHERE {{ {where} FILTER NOT EXISTS {{ ?item rdfs:label ?en FILTER(LANG(?en)="en") }} '
                f'?item rdfs:label ?l }} GROUP BY ?item')
    time.sleep(pause)
    osm = run(f'SELECT DISTINCT ?item ?node ?way WHERE {{ {where} OPTIONAL {{ ?item wdt:P11693 ?node }} OPTIONAL {{ ?item wdt:P10689 ?way }} '
              f'FILTER(BOUND(?node) || BOUND(?way)) }}')
    time.sleep(pause)
    period = run(f'SELECT DISTINCT ?item ?period WHERE {{ {where} ?item wdt:P2348 ?p . ?p rdfs:label ?period FILTER(LANG(?period)="en") }}')
    time.sleep(pause)
    heritage = run(f'SELECT DISTINCT ?item ?h WHERE {{ {where} ?item wdt:P1435 ?d . ?d rdfs:label ?h FILTER(LANG(?h)="en") }}')
    return assemble_wikidata(base, cls, country, wp, other, osm, period, heritage, scope)


def assemble_wikidata(base, cls, country, wp, other, osm, period, heritage, scope="megalithic") -> list[dict]:
    items = {}
    for r in base:
        q = _qid(r["item"])
        lat, lon = _wkt(r.get("coord") or r.get("wkt"))
        if lat is None:
            continue
        it = items.setdefault(q, {"lat": lat, "lon": lon, "label": None, "classes": set(), "country": None, "wp": None,
                                  "other": None, "osm": [], "periods": set(), "heritage": set()})
        it["label"] = it["label"] or r.get("label")
    def each(rows, field):
        for r in rows:
            it = items.get(_qid(r["item"]))
            if it is not None:
                yield it, r.get(field)
    for it, v in each(cls, "cl"):
        it["classes"].add(v)
    for it, v in each(country, "country"):
        it["country"] = it["country"] or v
    for it, v in each(wp, "wp"):
        it["wp"] = it["wp"] or v
    for it, v in each(other, "label"):
        it["other"] = it["other"] or v
    for r in osm:
        it = items.get(_qid(r["item"]))
        if it is not None:
            if r.get("node"):
                it["osm"].append("n" + r["node"])
            if r.get("way"):
                it["osm"].append("w" + r["way"])
    for it, v in each(period, "period"):
        it["periods"].add(v)
    for it, v in each(heritage, "h"):
        it["heritage"].add(v)
    out = []
    for q, it in items.items():
        classes = {c.lower() for c in it["classes"] if c}
        if classes & SKIP_CLASSES:
            continue
        kinds = sorted({CLASS_KINDS[c] for c in classes if c in CLASS_KINDS})
        if scope == "archaeological" and not kinds:
            kinds = ["archaeological_site"]
        kinds = kinds or ["megalith"]
        megalithic = any(k not in NOT_MEGALITHIC for k in kinds) and (scope == "megalithic" or bool(classes & set(CLASS_KINDS)))
        name = it["label"] or it["other"] or ""
        enwiki = it["wp"].rsplit("/", 1)[-1].replace("_", " ") if it["wp"] else None
        if enwiki:
            from urllib.parse import unquote
            enwiki = unquote(enwiki)
        out.append({"name": name, "alt_names": [it["other"]] if it["label"] and it["other"] else [], "lat": it["lat"], "lon": it["lon"],
                    "country": it["country"], "kinds": kinds, "megalithic": megalithic, "periods": sorted(it["periods"]),
                    "heritage": sorted(it["heritage"]), "keys": [f"wd:{q}"] + [f"osm:{o}" for o in it["osm"]],
                    "external_ids": {"wikidata": q, "osm": it["osm"], "enwiki": enwiki},
                    "source": {"origin": "wikidata", "record": q, "url": f"https://www.wikidata.org/wiki/{q}", "license": "CC0-1.0"}})
    return out


# ---------------------------------------------------------------- Wikidata: objects (artefacts, tools, devices, texts)

OBJECT_ROOT = "Q220659"  # archaeological artefact
# Classes under 'archaeological artefact' that are not ancient objects (stamps, fossils, museum taxidermy, later paintings,
# field systems and kiln sites, which belong with sites).
OBJECT_SKIP = re.compile(r"stamp|fossil|footprint|animal track|coprolite|dinosaur|mounted animal|emaki|kakemono|shigajiku|"
                         r"scroll painting|ridge and furrow|kiln|^feature$|earthquake disaster|^capital$|cartulary|^rarity$")
OBJECT_SKIP_NAMES = {"Technofossil", "Blood antiquities", "Alan the Dinosaur"}  # ideas and fossils, not objects
OBJECT_CLASS_KINDS = [  # (pattern on the class label, kind); the first match wins
    (r"runestone|mask stone|inscribed|ostracon|cuneiform", "inscription"), (r"curse tablet|wax tablet|clay tablet|^tablet$", "tablet"),
    (r"codex|scroll|rotulus|manuscript|discovered text", "text"), (r"hoard", "hoard"), (r"sarcophag", "sarcophagus"),
    (r"mummy|mummies|bog body|human remains|animal remains", "human_remains"), (r"petroglyph|cup and ring|cup marked", "rock_art"),
    (r"seal|impression", "seal"), (r"palette|golden hat|cong|monstrance|grave good|kernos", "ritual_object"),
    (r"amphora|krater|vase|kylix|oenochoe|rhyton|hydria|situla|pithos|pot\b|patera|phiale|aryballos|skyphos|dinos|olpe|lekythos|"
     r"pottery", "vessel"),
    (r"projectile|arrowhead|club|gada", "weapon"), (r"petrosphere", "stone_sphere"), (r"bâton", "tool"), (r"carved stone", "relief"),
    (r"astronomical ceiling", "calendar"),
]
OBJECT_NAME_KINDS = [  # for items only classed as 'archaeological artefact' or 'find': read the kind from the name
    (r"mechanism|computer|clock|astrolabe|orrery|south-pointing|lens(es)?\b", "mechanism"), (r"calendar", "calendar"),
    (r"sky disc|sun chariot|disc\b|disk\b", "astronomical_instrument"),
    (r"sword|dagger|axe|spear|helm\b|helmet|shield|arrow|mace|bows?\b|seax|cannon", "weapon"),
    (r"venus|figurine|statuette|idol|figures?\b|zemi", "figurine"),
    (r"buddha|bodhisattva|yakshi|shiva|kouros|bust\b|head\b|torso|warrior|victory|scribe|lion\b|priest-king|valkyrie|goddess|odin",
     "statue"),
    (r"letters?\b|edicts?\b|library|psalter|despatch|testament|treaty|papyrus|codex|scroll|manuscript|texts?\b|book\b|tables of", "text"),
    (r"stele|stela|obelisk|pillar|monolith|slab|stones?\b|inscription|runic|bilingual|tariff|prism|cylinder|ostraca|epitaph|kudurru",
     "inscription"),
    (r"tablet", "tablet"), (r"seal\b", "seal"), (r"map\b|forma urbis", "map"),
    (r"brooch|torc|necklace|ring\b|fibula|bracelet|pendant|earring|diadem|crown|collar|gorget|buckle|amber\b", "jewellery"),
    (r"cup\b|bowl|vase|jar\b|cauldron|jug|flask|vessel|beaker|goblet|chalice|pot\b|amphora|pithos|plate\b|dish\b|lanx|service\b|"
     r"ware\b|canteen|ladle|frying pan|pottery|ceramics|lamp\b", "vessel"),
    (r"hoard|treasure|cache\b", "hoard"), (r"casket|reliquary|shrine|altar|throne|seat\b|drums?\b|frontlets|scepter|sceptre|menat|cippi",
                                         "ritual_object"),
    (r"mask|figurehead|sculpture|statue|ivories|ivory", "figurine"), (r"wagon|chariot|boat|canoe|ships?\b|cog\b|paddle", "vehicle"),
    (r"tool|sickle|hammer|chisel|drill|loom|plough|spindle|net\b|mould|moulds|hook\b", "tool"),
    (r"bone|skull|skeleton|body\b|man\b|woman\b|child\b|boy\b|girl\b|princess|burial|mummy|mummies", "human_remains"),
    (r"textile|tapestry|cloth|shroud|hood\b|mantel|shoe\b|girdle", "textile"),
    (r"relief|panel|plaque|frieze|mosaic|painting", "relief"), (r"coin|penny|medallion|mirror|gold|silver|bronze|iron|copper", "metalwork"),
]


def _object_kind(classes: set[str], name: str) -> list[str]:
    kinds = []
    for c in classes:
        for pat, k in OBJECT_CLASS_KINDS:
            if re.search(pat, c):
                kinds.append(k)
                break
    if not kinds:
        for pat, k in OBJECT_NAME_KINDS:
            if re.search(pat, name.lower()):
                kinds.append(k)
                break
    if "out-of-place artifact" in classes:
        kinds.append("anomalous")
    return list(dict.fromkeys(kinds)) or ["artefact"]


def wikidata_object_records(endpoints=None, client=None, pause: float = 3.0, chunk: int = 350) -> list[dict]:
    """Every archaeological artefact on Wikidata with an English Wikipedia article, with where it was found and where it is."""
    run = lambda q: _sparql(q, endpoints, client=client)  # noqa: E731
    base = run(f'SELECT DISTINCT ?item ?label ?cl WHERE {{ ?item wdt:P31 ?cls . ?cls wdt:P279* wd:{OBJECT_ROOT} . '
               '?a schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . '
               '?item rdfs:label ?label FILTER(LANG(?label)="en") ?cls rdfs:label ?cl FILTER(LANG(?cl)="en") }')
    items = sorted({_qid(r["item"]) for r in base})
    parts = {name: [] for name in OBJECT_QUERIES}
    for name, tpl in OBJECT_QUERIES.items():
        for i in range(0, len(items), chunk):
            time.sleep(pause)
            parts[name] += run(tpl.format(v=" ".join("wd:" + q for q in items[i:i + chunk])))
    return assemble_wikidata_objects(base, **parts)


SKOS = "<http://www.w3.org/2004/02/skos/core#altLabel>"
OBJECT_QUERIES = {
    "wp": "SELECT ?item ?title WHERE {{ VALUES ?item {{ {v} }} ?a schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title }}",
    "desc": 'SELECT ?item ?desc WHERE {{ VALUES ?item {{ {v} }} ?item schema:description ?desc FILTER(LANG(?desc)="en") }}',
    "alt": 'SELECT ?item ?alt WHERE {{ VALUES ?item {{ {v} }} ?item ' + SKOS + ' ?alt FILTER(LANG(?alt)="en") }}',
    "coord": "SELECT ?item ?c WHERE {{ VALUES ?item {{ {v} }} ?item wdt:P625 ?c }}",
    "found": 'SELECT ?item ?pl ?pc WHERE {{ VALUES ?item {{ {v} }} ?item wdt:P189 ?place . '
             'OPTIONAL {{ ?place rdfs:label ?pl FILTER(LANG(?pl)="en") }} OPTIONAL {{ ?place wdt:P625 ?pc }} }}',
    "coll": 'SELECT ?item ?cl WHERE {{ VALUES ?item {{ {v} }} ?item wdt:P195 ?c . ?c rdfs:label ?cl FILTER(LANG(?cl)="en") }}',
    "loc": 'SELECT ?item ?ll WHERE {{ VALUES ?item {{ {v} }} ?item wdt:P276 ?l . ?l rdfs:label ?ll FILTER(LANG(?ll)="en") }}',
    "mat": 'SELECT ?item ?ml WHERE {{ VALUES ?item {{ {v} }} ?item wdt:P186 ?m . ?m rdfs:label ?ml FILTER(LANG(?ml)="en") }}',
    "date": "SELECT ?item ?inc ?disc WHERE {{ VALUES ?item {{ {v} }} OPTIONAL {{ ?item wdt:P571 ?inc }} OPTIONAL {{ ?item wdt:P575 ?disc }} "
            "FILTER(BOUND(?inc) || BOUND(?disc)) }}",
    # The country an object comes from (country of origin, else the country of its find spot), never where a museum keeps it.
    "country": 'SELECT ?item ?cl WHERE {{ VALUES ?item {{ {v} }} {{ ?item wdt:P495 ?c }} UNION {{ ?item wdt:P189 ?pl . ?pl wdt:P17 ?c }} '
               '?c rdfs:label ?cl FILTER(LANG(?cl)="en") }}',
}


def assemble_wikidata_objects(base, wp=(), desc=(), alt=(), coord=(), found=(), coll=(), loc=(), mat=(), date=(), country=()) -> list[dict]:
    from urllib.parse import quote

    from app.subject_sources import wikidata_year

    items: dict[str, dict] = {}
    for r in base:
        it = items.setdefault(_qid(r["item"]), {"label": r.get("label"), "classes": set(), "alt": [], "mat": [], "coll": None, "loc": None,
                                                 "found": None, "fc": (None, None), "c": (None, None), "inc": None, "disc": None,
                                                 "country": None, "wp": None, "desc": None})
        if r.get("cl") or r.get("cls"):
            it["classes"].add((r.get("cl") or r.get("cls")).lower())
    def each(rows):
        for r in rows:
            it = items.get(_qid(r["item"]))
            if it is not None:
                yield it, r
    for it, r in each(wp):
        it["wp"] = it["wp"] or r.get("title")
    for it, r in each(desc):
        it["desc"] = it["desc"] or r.get("desc")
    for it, r in each(alt):
        if r.get("alt") and r["alt"] not in it["alt"]:
            it["alt"].append(r["alt"])
    for it, r in each(coord):
        it["c"] = it["c"] if it["c"][0] is not None else _wkt(r.get("c"))
    for it, r in each(found):
        it["found"] = it["found"] or r.get("pl")
        if it["fc"][0] is None and r.get("pc"):
            it["fc"] = _wkt(r["pc"])
    for it, r in each(coll):
        it["coll"] = it["coll"] or r.get("cl")
    for it, r in each(loc):
        it["loc"] = it["loc"] or r.get("ll")
    for it, r in each(mat):
        if r.get("ml") and r["ml"] not in it["mat"]:
            it["mat"].append(r["ml"])
    for it, r in each(date):
        it["inc"] = it["inc"] or r.get("inc")
        it["disc"] = it["disc"] or r.get("disc")
    for it, r in each(country):
        it["country"] = it["country"] or r.get("cl")
    out = []
    for q, it in items.items():
        if not it["label"] or any(OBJECT_SKIP.search(c) for c in it["classes"]) or it["label"] in OBJECT_SKIP_NAMES:
            continue
        made_year = re.match(r"^\s*\+?0*(\d{3,4})-", it["inc"] or "")
        if made_year and int(made_year.group(1)) > 1800:  # made in modern times
            continue
        kinds = _object_kind(it["classes"], it["label"])
        anomalous = "anomalous" in kinds
        kinds = [k for k in kinds if k != "anomalous"]
        lat, lon = it["c"] if it["c"][0] is not None else it["fc"]
        disc = re.match(r"^\s*\+?0*(\d{3,4})-", it["disc"] or "")
        url = f"https://www.wikidata.org/wiki/{q}"
        rec = {"name": it["label"], "category": "object", "alt_names": it["alt"][:6], "lat": lat, "lon": lon, "country": it["country"],
               "kinds": kinds, "megalithic": False, "material": ", ".join(it["mat"][:5]) or None, "held_at": it["coll"] or it["loc"],
               "keys": [f"wd:{q}"], "external_ids": {"wikidata": q, "enwiki": it["wp"]},
               "source": {"origin": "wikidata", "record": q, "url": url, "license": "CC0-1.0"}}
        if it["found"] or disc:
            rec["found_at"] = {"place": it["found"], "year_found": int(disc.group(1)) if disc else None,
                               "lat": it["fc"][0], "lon": it["fc"][1], "source": {"title": "Wikidata", "url": url}}
        made = wikidata_year(it["inc"], astronomical=True) if it["inc"] else None
        if made:
            rec["mainstream_date"] = {"from": made, "to": None, "basis": "Date of making as recorded on Wikidata.",
                                      "source": {"title": "Wikidata", "url": url}}
        if it["desc"]:
            wiki = f"https://en.wikipedia.org/wiki/{quote(it['wp'].replace(' ', '_'))}" if it["wp"] else url
            rec["mainstream_reading"] = {"summary": it["desc"][:1].upper() + it["desc"][1:] + ".",
                                         "source": {"title": "Wikidata description" + (" (see the Wikipedia article)" if it["wp"] else ""), "url": wiki}}
        if anomalous:  # Wikidata classes it as an out-of-place artefact: its reading is disputed
            rec["status"] = "contested_interpretation"
        if kinds == ["rock_art"] and lat is not None:  # a carved rock stays where it is: it belongs with the sites
            rec["category"], rec["megalithic"] = "site", False
        out.append(rec)
    return out


# ---------------------------------------------------------------- OpenStreetMap
MEGALITH_FILTERS = ['nwr["megalith_type"]{bb}', 'nwr["site_type"="megalith"]{bb}', 'nwr["archaeological_site"="megalith"]{bb}']
ARCH_FILTERS = ['nwr["historic"="archaeological_site"]{bb}']
WORLD_TILES = [(s, w, n, e) for s, n in [(-90, -30), (-30, 0), (0, 30), (30, 45), (45, 55), (55, 90)]
               for w, e in [(-180, -60), (-60, -15), (-15, 0), (0, 10), (10, 30), (30, 60), (60, 100), (100, 140), (140, 180)]]


def _overpass(q: str, endpoints=None, client=None, timeout: float = 240.0) -> list[dict]:
    errors = []
    for ep in endpoints or OVERPASS_ENDPOINTS:
        for attempt in range(2):
            try:
                c = client or httpx.Client(timeout=timeout, headers={"User-Agent": UA})
                r = c.post(ep, data={"data": q}, headers={"User-Agent": UA})
                if r.status_code in (429, 500, 502, 503, 504):
                    errors.append(f"{ep}: HTTP {r.status_code}")
                    time.sleep(10 * (attempt + 1))
                    continue
                r.raise_for_status()
                return r.json()["elements"]
            except (httpx.HTTPError, ValueError, KeyError) as e:
                errors.append(f"{ep}: {e}")
                break
    raise FetchError("OpenStreetMap (Overpass) couldn't be reached: " + "; ".join(errors[-4:]))


def osm_records(scope: str = "megalithic", bbox: tuple | None = None, endpoints=None, client=None, pause: float = 2.0,
                on_tile=None) -> list[dict]:
    """OSM features in the scope. 'archaeological' needs a bounding box (south, west, north, east): it's too big otherwise."""
    if scope == "archaeological" and not bbox:
        raise FetchError("Importing every archaeological site from OpenStreetMap needs a bounding box (south, west, north, east).")
    filters = MEGALITH_FILTERS if scope == "megalithic" else ARCH_FILTERS
    tiles = [tuple(bbox)] if bbox else WORLD_TILES
    found = {}
    def fetch(t, depth=0):
        bb = "({},{},{},{})".format(*t)
        q = "[out:json][timeout:180];(" + "".join(f.format(bb=bb) + ";" for f in filters) + ");out center tags;"
        try:
            for el in _overpass(q, endpoints, client):
                found[f'{el["type"][0]}{el["id"]}'] = el
        except FetchError:
            if depth >= 2:
                raise
            s, w, n, e = t
            ms, mw = (s + n) / 2, (w + e) / 2
            for sub in [(s, w, ms, mw), (s, mw, ms, e), (ms, w, n, mw), (ms, mw, n, e)]:
                fetch(sub, depth + 1)
        if on_tile:
            on_tile(t, len(found))
        time.sleep(pause)
    for t in tiles:
        fetch(t)
    return [r for r in (osm_element_record(el, scope) for el in found.values()) if r]


def osm_element_record(el: dict, scope: str = "megalithic") -> dict | None:
    tags = el.get("tags") or {}
    lat, lon = (el.get("lat"), el.get("lon")) if "lat" in el else ((el.get("center") or {}).get("lat"), (el.get("center") or {}).get("lon"))
    if lat is None:
        return None
    oid = f'{el["type"][0]}{el["id"]}'
    raw_types = [tags.get(k, "") for k in ("megalith_type", "site_type", "archaeological_site", "tomb", "historic")]
    kinds = sorted({OSM_KINDS[t.strip().lower()] for v in raw_types for t in v.split(";") if t.strip().lower() in OSM_KINDS})
    if scope == "archaeological" and not kinds:
        kinds = ["archaeological_site"]
    kinds = kinds or ["megalith"]
    megalithic = scope == "megalithic" or any(tags.get(k) for k in ("megalith_type",)) or tags.get("site_type") == "megalith" \
        or tags.get("archaeological_site") == "megalith"
    name = tags.get("name:en") or tags.get("name") or ""
    alts = [tags[k] for k in ("name", "int_name", "old_name", "alt_name", "loc_name", "official_name") if tags.get(k) and tags[k] != name]
    alts = [a.strip() for v in alts for a in v.split(";") if a.strip()]
    keys = [f"osm:{oid}"]
    wd = tags.get("wikidata")
    if wd and re.match(r"^Q\d+$", wd):
        keys.append(f"wd:{wd}")
    periods = [p.strip() for p in (tags.get("historic:period") or tags.get("historic:civilization") or "").split(";") if p.strip()]
    kind = {"n": "node", "w": "way", "r": "relation"}[oid[0]]
    return {"name": name, "alt_names": alts[:10], "lat": lat, "lon": lon, "country": None, "kinds": kinds, "megalithic": bool(megalithic),
            "periods": periods, "heritage": [f"heritage level {tags['heritage']}"] if tags.get("heritage") else [], "keys": keys,
            "external_ids": {"osm": [oid], **({"wikidata": wd} if wd and re.match(r"^Q\d+$", wd) else {})},
            "source": {"origin": "osm", "record": oid, "url": f"https://www.openstreetmap.org/{kind}/{oid[1:]}",
                       "license": "ODbL-1.0 (© OpenStreetMap contributors)"}}


# ---------------------------------------------------------------- files
FIELD_ALIASES = {
    "name": ("name", "title", "site", "site_name", "label", "monument", "nom", "nombre"),
    "lat": ("lat", "latitude", "y", "lat_dd", "decimallatitude"),
    "lon": ("lon", "lng", "long", "longitude", "x", "lon_dd", "decimallongitude"),
    "kind": ("kind", "kinds", "type", "site_type", "class", "category", "megalith_type"),
    "country": ("country", "pays", "nation"),
    "wikidata": ("wikidata", "qid", "wikidata_id"),
    "notes": ("notes", "description", "comment", "remarks"),
    "url": ("url", "link", "source", "source_url", "reference"),
    "date_from": ("date_from", "from", "start", "begin", "date"),
    "date_to": ("date_to", "to", "end"),
    "azimuth": ("azimuth", "azimuth_deg", "orientation", "bearing", "axis_azimuth"),
}


def _pick(row: dict, field: str):
    low = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for a in FIELD_ALIASES[field]:
        v = low.get(a)
        if v not in (None, ""):
            return v
    return None


def _kind_from(text) -> list[str]:
    t = str(text or "").strip().lower().replace(" ", "_").replace("-", "_")
    if not t:
        return []
    from app.sites import KINDS

    if t in KINDS:
        return [t]
    for raw, k in {**{c.replace(" ", "_"): k for c, k in CLASS_KINDS.items()}, **OSM_KINDS}.items():
        if raw == t or raw in t:
            return [k]
    return ["other"]


def _file_record(row: dict, fname: str, n: int, origin: str = "file") -> dict:
    name = str(_pick(row, "name") or "").strip()
    lat, lon = _pick(row, "lat"), _pick(row, "lon")
    wd = str(_pick(row, "wikidata") or "").strip()
    wd = wd.rsplit("/", 1)[-1] if wd else ""
    try:
        latf, lonf = round(float(lat), 6), round(float(lon), 6)
    except (TypeError, ValueError):
        latf = lonf = None
    rid = hashlib.sha1(f"{fname}|{name}|{latf}|{lonf}".encode()).hexdigest()[:12]
    keys = [f"file:{rid}"] + ([f"wd:{wd}"] if re.match(r"^Q\d+$", wd) else [])
    url = _pick(row, "url")
    rec = {"name": name, "lat": latf, "lon": lonf, "country": _pick(row, "country"), "kinds": _kind_from(_pick(row, "kind")),
           "megalithic": True, "keys": keys, "external_ids": {"wikidata": wd} if re.match(r"^Q\d+$", wd) else {},
           "source": {"origin": origin, "record": rid, "url": url if url and str(url).startswith("http") else "", "name": fname[:160],
                      "license": "as given by the file's publisher"}}
    if _pick(row, "notes"):
        rec["notes"] = str(_pick(row, "notes"))[:2000]
    return rec


def parse_file(fname: str, text: str) -> list[dict]:
    """Read sites from CSV, GeoJSON, KML or JSON. Columns are matched by common names (name, lat, lon, type, ...)."""
    low = fname.lower()
    stripped = text.lstrip()
    if low.endswith((".geojson",)) or (low.endswith(".json") and '"FeatureCollection"' in text[:2000]):
        return _geojson(fname, json.loads(text))
    if low.endswith(".kml") or stripped.startswith("<?xml") or stripped.startswith("<kml"):
        return _kml(fname, text)
    if low.endswith(".json"):
        data = json.loads(text)
        rows = data.get("records") or data.get("sites") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise FetchError("A JSON file should be a list of sites or {\"records\": [...]}.")
        return [_file_record(r, fname, i) for i, r in enumerate(rows) if isinstance(r, dict)]
    sample = text[:5000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    if not rows:
        raise FetchError("The file has no rows.")
    return [_file_record(r, fname, i) for i, r in enumerate(rows)]


def _centroid(coords) -> tuple:
    pts = []
    def walk(c):
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            pts.append(c)
        elif isinstance(c, (list, tuple)):
            for x in c:
                walk(x)
    walk(coords)
    if not pts:
        return None, None
    return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)


def _geojson(fname: str, data: dict) -> list[dict]:
    feats = data.get("features") if data.get("type") == "FeatureCollection" else [data]
    out = []
    for i, f in enumerate(feats or []):
        geom = (f or {}).get("geometry") or {}
        lat, lon = _centroid(geom.get("coordinates"))
        props = dict((f or {}).get("properties") or {})
        props.setdefault("lat", lat)
        props.setdefault("lon", lon)
        out.append(_file_record(props, fname, i))
    return out


def _kml(fname: str, text: str) -> list[dict]:
    root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    out = []
    for i, pm in enumerate(el for el in root.iter() if el.tag.split("}")[-1] == "Placemark"):
        name = desc = coords = None
        for el in pm.iter():
            tag = el.tag.split("}")[-1]
            if tag == "name" and name is None:
                name = (el.text or "").strip()
            elif tag == "description" and desc is None:
                desc = re.sub(r"<[^>]+>", " ", el.text or "").strip()
            elif tag == "coordinates" and coords is None:
                coords = el.text or ""
        pts = [p.split(",") for p in (coords or "").split() if "," in p]
        if not pts:
            continue
        lon = sum(float(p[0]) for p in pts) / len(pts)
        lat = sum(float(p[1]) for p in pts) / len(pts)
        out.append(_file_record({"name": name, "lat": lat, "lon": lon, "notes": desc}, fname, i))
    return out


# ---------------------------------------------------------------- new research
LEAD_SEARCHES = ["megalith|megalithic", "dolmen|menhir|cromlech|nuraghe", "stone circle|standing stones|stone row|passage tomb|chambered cairn",
                 "monumental enclosure|stone alignment|archaeoastronomy"]


def leads(email: str = "", days: int = 365, per_page: int = 25, client=None) -> list[dict]:
    """Recent works whose titles mention megalithic monuments (OpenAlex: papers, preprints, datasets and independent
    researchers' deposits alike), to read and add as sites when they give a place."""
    from app.scholarly import _plain, rebuild_abstract

    today = date.today()
    since = (today - timedelta(days=days)).isoformat()
    c = client or httpx.Client(timeout=30, headers={"User-Agent": UA})
    out = []
    for term in LEAD_SEARCHES:
        params = {"filter": f"title.search:{term},from_publication_date:{since},to_publication_date:{today.isoformat()}",
                  "sort": "publication_date:desc", "per-page": per_page,
                  "select": "id,doi,display_name,publication_date,primary_location,authorships,abstract_inverted_index,type"}
        if email:
            params["mailto"] = email
        try:
            r = c.get("https://api.openalex.org/works", params=params)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise FetchError(f"OpenAlex couldn't be reached: {e}") from None
        for w in r.json().get("results", []):
            loc = w.get("primary_location") or {}
            out.append({"id": w.get("id"), "title": _plain(w.get("display_name") or ""), "date": w.get("publication_date"),
                        "doi": (w.get("doi") or "").removeprefix("https://doi.org/") or None, "type": w.get("type"),
                        "url": w.get("doi") or (loc.get("landing_page_url") if loc else None),
                        "venue": ((loc.get("source") or {}).get("display_name") if loc else None),
                        "authors": [a["author"]["display_name"] for a in (w.get("authorships") or [])[:4] if a.get("author")],
                        "abstract": rebuild_abstract(w.get("abstract_inverted_index"))[:800], "search": term})
    seen, uniq = set(), []
    for x in sorted(out, key=lambda x: x.get("date") or "", reverse=True):
        if x["id"] not in seen:
            seen.add(x["id"])
            uniq.append(x)
    return uniq
