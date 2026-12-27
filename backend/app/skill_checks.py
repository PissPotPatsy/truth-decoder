"""The app's own figures for what the archaeology skills report.

Five skills file analyses as free-form JSON: the megalithic-engineering-calculator, the geological-weathering-evaluator,
the anomalous-archaeometry-analyzer, the universal-symbol-tracer, and the archaeological-intelligence-orchestrator, which
chains them into one dossier. Each function here takes a skill's parsed JSON and an issues list, keeps a clean, bounded
payload, and redoes the physics and bookkeeping with the constants the skills themselves state, so the app can show its
figures beside the skill's.

Pure functions: no database, no network. Each returns (payload, checks), checks being {"kind", "result"} like
app.skills.archaeo_checks. Problems with the skill's output go into issues as one plain-English sentence each.
Nothing here raises on odd input."""
from __future__ import annotations

import math
import re
from datetime import datetime
from functools import wraps

from app import materials

# ---------------------------------------------------------------- the skills' own constants
G = 9.81
MAX_LIST, MAX_STR, MAX_DEPTH = 50, 2000, 5
TOLERANCE = 0.25  # a claimed figure more than 25% outside the app's range is flagged
LIMIT = 1e15  # larger magnitudes are treated as unusable

DENSITY_G_CM3 = {"granite": (2.6, 2.8), "limestone": (2.3, 2.6), "andesite": (2.5, 2.8), "basalt": (2.9, 3.1)}
# (name, friction, where that comes from). _surface() reads which one a phrase means.
NO_SOURCE = "a working value; no source was found for it"
MUD = ("wood on wetted mud or silt", (0.15, 0.25), NO_SOURCE)
DAMP_SAND = ("wood on damp sand", (0.30, 0.40), "small-sledge lab tests, Fall and others 2014, doi 10.1103/PhysRevLett.112.175502; the sand and how wet it is matter, and too much water raises it again")
TRACKS = ("wood on wooden rollers or tracks", (0.05, 0.10), "for greased timber rails, engineers put grease at 0.05 and tallow at about 0.1 (Richards and Whitby 1997); for rollers it is a working value")
DRY_SAND = ("wood on dry sand or soil", (0.35, 0.50), NO_SOURCE)
DEFAULT_SURFACE = DRY_SAND
PULL_N = (150.0, 200.0)  # a working value for hauling all day
SHORT_PULL_N = 300.0  # 130 people, 40 t, 1 in 20, greased rails: the 1994 Stonehenge trial (Richards and Whitby 1997), if the grease was at 0.05
WET_SOIL_KPA = 150.0
HIGH_ALTITUDE_M = 2500.0
GRANITE_PER_CU = (3.7, 4.7)  # cm3 of granite removed per cm3 of copper lost, loose quartz slurry; no source found
CU_G_CM3 = 8.96
CHARCOAL_PER_KG_CU = (15.0, 20.0)  # no source found
CHARCOAL_SOURCED = (20.0, 40.0)  # a Penn Museum article on metalworkers' fuel: at least 20 in historic European records, up to 40 in smelting trials
COPPER_ASSUMED = (f"copper ratio {GRANITE_PER_CU[0]} to {GRANITE_PER_CU[1]} cm³ of granite for each cm³ of copper: {NO_SOURCE}. One weighed trial, with corundum in place of quartz sand, gave 5.8 (Kruglyakov 2018)")

ROCK_KG_M3 = 2500.0
PURITY = 0.9
C_EFF_KG_M3 = (0.03, 0.05)

FREEHAND_RUNOUT_MM = 0.05
POWER_FEED_MM_PER_REV = 1.0  # a mark for a closer look; no source found
ANCIENT_MAX_C = 1250.0  # top of the hottest documented ancient process in the analyzer's table (iron bloomery)
TEMP_MARGIN_C = 50.0
MODERN = "electrolysis or modern high-temperature processing"
PLATINUM_MAX_C = 1100.0
# (name, pattern, documented range in deg C or None, what it needs beyond an ancient furnace, which temperature the range is, note)
PROCESS_TABLE = [
    ("aluminium", r"\balumini?um\b", None, MODERN, None, None),
    ("titanium", r"\btitanium\b", None, MODERN, None, None),
    # Handwerker, Lechtman et al. 1990 (https://mci.si.edu/node/1202581): the La Tolita alloys were sintered and stayed under 1,100 °C.
    ("platinum", r"\bplatinum\b", None, None, None, "sintering platinum grains with gold below 1,100 °C is documented in pre-Hispanic Ecuador and "
                                                    "Colombia (La Tolita-Tumaco)"),
    ("meteoritic iron", r"\bmeteor\w*", None, None, None, "worked from metal found ready made, so nothing had to be smelted"),
    # Rehren and Papakhristu 2000, "Cutting Edge Technology: The Ferghana Process of medieval crucible steel smelting", Metalla 7.2.
    ("crucible steel", r"\bcrucible steel\b|\bwootz\b|\bbulat\b|\bp[uū]l[aā]d\b", None, None, None,
     "crucible steel made at about 1,400 °C is documented at Akhsiket, Uzbekistan, 9th to 12th centuries AD"),
    ("cast iron", r"\b(?:cast|pig) iron\b", (1150.0, 1200.0), "blast furnace", "melting", None),
    ("iron bloomery", r"\bbloom(?:ery|s)?\b|\biron\b", (1100.0, 1250.0), None, "smelting", None),
    ("bronze", r"\bbronzes?\b", (950.0, 1050.0), None, "melting", None),
    ("copper", r"\bcopper\b", (1085.0, 1085.0), None, "melting", None),
]
MELTED_RE = re.compile(r"(?<!without )(?<!not )(?<!never )\b(?:melt(?:ed|ing)?(?!\s+(?:point|temp))|molten|cast(?:ing)?|fused|fusion)\b|\bpure platinum\b", re.I)
SINTERED_RE = re.compile(r"(?<!not )(?<!never )\bsinter", re.I)  # sintering may involve molten or pure gold; the platinum stays solid
CONSUMER_RE = re.compile(r"phone|i ?pad|consumer|photogrammetr|\bapps?\b|hobby|polycam|scaniverse|kiri engine|kinect|webcam|\bdiy\b", re.I)
NOT_CALIBRATED_RE = re.compile(r"^\s*(?:no|none|not|n/?a|unknown|false|uncertified)\b|\bun-?calibrated\b|(?:\b(?:not|never)|n't)\s+(?:\w+\s+){0,2}calibrated\b"
                               r"|\b(?:no|without|lacks|lacking|missing)\s+(?:\w+\s+)?calibration\b"
                               r"|\bcalibration\s+(?:\w+\s+)?(?:unknown|unstated|missing|absent|none|not\s+\w+)\b", re.I)
UNPROVENANCED_RE = re.compile(r"unprovenanc|antiquities market|art market|private collection|auction|dealer|purchased|bought", re.I)
MODERN_METHOD_RE = re.compile(r"electroly|hall.?h[eé]roult|kroll|vacuum|induction|plasma|electric arc", re.I)

SKILL_NAMES = {
    "engineering": "megalithic-engineering-calculator",
    "weathering": "geological-weathering-evaluator",
    "archaeometry": "anomalous-archaeometry-analyzer",
    "astronomy": "archaeoastronomy-verifier",
    "symbols": "universal-symbol-tracer",
    "orchestrator": "archaeological-intelligence-orchestrator",
}
PHASES = [
    {"n": 1, "title": "Geological and Subsurface Baseline", "skill": SKILL_NAMES["weathering"], "key": "geological_baseline"},
    {"n": 2, "title": "Megalithic Structural Physics and Logistics", "skill": SKILL_NAMES["engineering"], "key": "engineering_physics"},
    {"n": 3, "title": "Materials Science and Precision Metrology", "skill": SKILL_NAMES["archaeometry"], "key": "metrology_and_tooling"},
    {"n": 4, "title": "Archaeoastronomy and Precessional Horizons", "skill": SKILL_NAMES["astronomy"], "key": "archaeoastronomy"},
    {"n": 5, "title": "Epigraphic and Global Symbol Tracing", "skill": SKILL_NAMES["symbols"], "key": "symbolic_and_textual_links"},
    # The dossier has no section of its own for phase 6: the skill puts textual references in symbolic_and_textual_links.
    {"n": 6, "title": "Textual and Esoteric Parity", "skill": None, "key": "symbolic_and_textual_links"},
    {"n": 7, "title": "Synthesis and Structured JSON Dossier", "skill": None, "key": "dual_paradigm_scorecard"},
]


# ---------------------------------------------------------------- reading free-form JSON
def _safe(fn):
    """Odd input must never break filing: a non-object is an issue, and an unexpected error becomes an issue too."""
    @wraps(fn)
    def run(obj, issues, *args, **kwargs):
        if not isinstance(issues, list):
            issues = []
        if not isinstance(obj, dict):
            issues.append("The analysis JSON isn't an object, so the app had nothing to check.")
            return {}, []
        try:
            return fn(obj, issues, *args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - the last guard; the tests fuzz for it never firing
            issues.append(f"The app couldn't finish checking this output ({type(exc).__name__}), so its own figures aren't shown.")
            return {}, []
    return run


def _key(k) -> str:
    """'Mass (t)', 'mass-t' and 'MASS_T' all read as mass_t; 'μ' as mu, 'θ' as theta, 'µm' as um, '°' as deg."""
    s = str(k).strip().lower()
    s = s.replace("μm", "um").replace("µm", "um").replace("μ", "mu").replace("µ", "mu").replace("θ", "theta").replace("°", "deg")
    s = re.sub(r"[()\[\]]", "", s)
    return re.sub(r"[\s\-/.]+", "_", s).strip("_")[:100]


def _keys(d) -> dict:
    if not isinstance(d, dict):
        return {}
    out = {}
    for k, v in d.items():
        out.setdefault(_key(k), v)
    return out


def _empty(v) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    return isinstance(v, (list, dict, tuple)) and not v


def _pick(d, *keys):
    """The first of several synonymous keys that has a value, as (key, value)."""
    if isinstance(d, dict):
        for k in keys:
            if not _empty(d.get(k)):
                return k, d[k]
    return None, None


def _present(v) -> bool:
    if isinstance(v, dict):
        return any(not _empty(x) for x in v.values())
    return not _empty(v) and not isinstance(v, bool)


def _flatten(d: dict, section: str) -> dict:
    """Merge a nested section (e.g. engineering_physics) into its parent; the parent's own keys win."""
    inner = d.get(section)
    if not isinstance(inner, dict):
        return d
    return {**_keys(inner), **{k: v for k, v in d.items() if k != section}}


def _p(*parts) -> str:
    """A field-path prefix for issue sentences: _p('geological_baseline', 'dissolution') -> 'geological_baseline.dissolution.'"""
    joined = ".".join(p for p in parts if p)
    return f"{joined}." if joined else ""


def _text(v, n: int = MAX_STR):
    if v is None or isinstance(v, (dict, list, tuple)):
        return None
    if isinstance(v, float) and not math.isfinite(v):
        return None
    s = str(v).strip()
    return s[:n] or None


def _shown(v) -> str:
    """An unusable value as it should read inside an issue sentence."""
    if isinstance(v, dict):
        return "(an object)"
    if isinstance(v, (list, tuple)):
        return "(a list)"
    if isinstance(v, float) and not math.isfinite(v):
        return repr(str(v))
    return repr(_text(v, 60))


def _bounded(v, budget: list, depth: int = 0):
    """A JSON-safe copy of free-form content, with lists, strings, depth and total size bounded. budget = [values, chars]."""
    if budget[0] <= 0 or budget[1] <= 0:
        return None
    budget[0] -= 1
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v if abs(v) <= LIMIT else None
    if isinstance(v, float):
        return v if math.isfinite(v) and abs(v) <= LIMIT else None
    if isinstance(v, str):
        s = v[:min(MAX_STR, budget[1])]
        budget[1] -= len(s)
        return s
    if depth >= MAX_DEPTH:
        return None
    if isinstance(v, dict):
        return {str(k)[:100]: _bounded(x, budget, depth + 1) for k, x in list(v.items())[:MAX_LIST]}
    if isinstance(v, (list, tuple)):
        return [_bounded(x, budget, depth + 1) for x in list(v)[:MAX_LIST]]
    return _bounded(str(v), budget, depth)


def _extras(d: dict, skip, size: tuple = (1500, 40000)) -> dict:
    """Everything the skill wrote that the app doesn't compute on, bounded, so nothing it said is lost."""
    budget = list(size)
    return {k: _bounded(v, budget) for k, v in list(d.items())[:MAX_LIST] if k not in skip and not _empty(v)}


def _list(v, field: str, issues: list, n: int = MAX_LIST) -> list:
    if _empty(v):
        return []
    if isinstance(v, dict):
        v = [v]
    if not isinstance(v, (list, tuple)):
        issues.append(f"{field} should be a list; it was ignored.")
        return []
    if len(v) > n:
        issues.append(f"{field} has {len(v)} entries; the app kept the first {n}.")
    return list(v)[:n]


_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_NUM_RE = re.compile(_NUM)
_RANGE_RE = re.compile(rf"({_NUM})\s*(?:-|–|—|to|and|\.\.)\s*({_NUM})")


def _finite(x):
    if isinstance(x, bool):
        return None
    try:
        x = float(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) and abs(x) <= LIMIT else None


_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_MAGNITUDES = {"hundred": 1e2, "thousand": 1e3, "million": 1e6, "billion": 1e9}
_MAGNITUDE = rf"({'|'.join(_MAGNITUDES)})s?\b"


def _number_text(v: str) -> str:
    """Text with its numbers in one plain form: '1,200' and '1 200' as 1200, '0,05' as 0.05, '1.5 × 10⁶' as 1.5e6, '2 million' as 2000000.0."""
    s = re.sub(r"[\u00a0\u2009\u202f]", " ", v.strip()[:200]).replace("−", "-")
    s = re.sub(r"(?<=\d)\s*[x×*·]\s*10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "e" + m.group(1).translate(_SUPERSCRIPTS), s)
    s = re.sub(r"(?<=\d)\s*[x×*·]\s*10\s*(?:\^|\*\*)\s*([-+]?\d+)", r"e\1", s)
    s = re.sub(r"(?<![\d.,])\d{1,3}(?: \d{3})+(?!\d)", lambda m: m.group(0).replace(" ", ""), s)
    s = re.sub(r"(?<![\d.,])\d{1,3}(?:\.\d{3}){2,}(?![\d.])", lambda m: m.group(0).replace(".", ""), s)
    s = re.sub(r"(?<![\d.,])0,(?=\d)", "0.", s)
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)  # thousands separators
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)  # decimal commas
    s = re.sub(r"(?<=\d)\s*(?:per\s?cent|pct)\b", "%", s, flags=re.I)
    s = re.sub(rf"({_NUM})(\s*(?:-|–|—|to|and)\s*)({_NUM})\s*{_MAGNITUDE}",
               lambda m: f"{float(m.group(1)) * _MAGNITUDES[m.group(4).lower()]!r}{m.group(2)}{float(m.group(3)) * _MAGNITUDES[m.group(4).lower()]!r}", s, flags=re.I)
    return re.sub(rf"({_NUM})\s*{_MAGNITUDE}", lambda m: repr(float(m.group(1)) * _MAGNITUDES[m.group(2).lower()]), s, flags=re.I)


def _range_text(v: str):
    s = _number_text(v)
    f = 0.01 if "%" in s else 1.0
    m = _RANGE_RE.search(s)
    if m:
        a, b = _finite(m.group(1)), _finite(m.group(2))
        if a is not None and b is not None:
            return min(a, b) * f, max(a, b) * f
    m = _NUM_RE.search(s)
    x = _finite(m.group(0)) if m else None
    return None if x is None else (x * f, x * f)


def _range(v, read_text=_range_text):
    """(low, high) from a number, a [low, high] list, a {low, high} object or a string like '0.15-0.25'; None if unusable."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = _finite(v)
        return None if x is None else (x, x)
    if isinstance(v, (list, tuple)):
        if not 1 <= len(v) <= 2:
            return None
        parts = [_range(x, read_text) for x in v]
        if any(p is None for p in parts):
            return None
        return min(p[0] for p in parts), max(p[1] for p in parts)
    if isinstance(v, dict):
        d = _keys(v)
        unit = _text(_pick(d, "unit", "units")[1], 40)
        if unit:  # {"value": 800, "unit": "kg"}
            d = {k: f"{x!r} {unit}" if isinstance(x, (int, float)) and not isinstance(x, bool) else x for k, x in d.items()}
        lo = _range(_pick(d, "low", "min", "lo", "from", "lower")[1], read_text)
        hi = _range(_pick(d, "high", "max", "hi", "to", "upper")[1], read_text)
        if lo or hi:
            lo, hi = lo or hi, hi or lo
            return min(lo[0], hi[0]), max(lo[1], hi[1])
        return _range(_pick(d, "value", "mid", "best", "estimate")[1], read_text)
    if isinstance(v, str):
        return read_text(v)
    return None


def _num(v):
    r = _range(v)
    return None if r is None else (r[0] + r[1]) / 2


# ---------------------------------------------------------------- figures with units
def _units(*groups) -> dict:
    return {name: size for names, size in groups for name in names.split("|")}


_LENGTH = _units(("nm|nanometer|nanometers|nanometre|nanometres", 1e-6), ("um|micron|microns|micrometer|micrometers|micrometre|micrometres", 1e-3),
                 ("mm|millimeter|millimeters|millimetre|millimetres", 1.0), ("cm|centimeter|centimeters|centimetre|centimetres", 10.0),
                 ("m|meter|meters|metre|metres", 1e3), ("km|kilometer|kilometers|kilometre|kilometres", 1e6), ("in|inch|inches|\"|″|”", 25.4),
                 ("ft|foot|feet|'|′|’", 304.8), ("yd|yard|yards", 914.4), ("thou|mil|mils", 0.0254), ("mi|mile|miles", 1609344.0))
_LETTERS = {k: v for k, v in _LENGTH.items() if k.isalpha()}
_UNITS = {  # each kind's units, in any one base; plain numbers are never converted
    "length": _LENGTH,
    "pitch": {**_LENGTH, **{f"{k}/{per}": v for k, v in _LENGTH.items() for per in ("rev", "revolution", "turn")}},
    "area": {**{f"{k}2": v * v for k, v in _LETTERS.items()}, **_units(("ha|hectare|hectares", 1e10), ("acre|acres", 4046856422.4))},
    "volume": {**{f"{k}3": v ** 3 for k, v in _LETTERS.items()}, **_units(("l|liter|liters|litre|litres", 1e6), ("ml|cc", 1e3))},
    "mass": _units(("t|tonne|tonnes|ton|tons|metric ton|metric tons|metric tonne|metric tonnes", 1e3), ("kg|kgs|kilo|kilos|kilogram|kilograms", 1.0),
                   ("g|gram|grams", 1e-3), ("mg", 1e-6), ("kt|kilotonne|kilotonnes", 1e6), ("lb|lbs|pound|pounds", 0.45359237),
                   ("oz|ounce|ounces", 0.028349523125), ("short ton|short tons", 907.18474), ("long ton|long tons", 1016.0469088)),
    "force": _units(("n|newton|newtons", 1.0), ("kn|kilonewton|kilonewtons", 1e3), ("meganewton|meganewtons", 1e6), ("kgf", 9.80665),
                    ("tf", 9806.65), ("lbf", 4.4482216152605)),
    "pressure": _units(("pa|pascal|pascals", 1e-3), ("kpa|kn/m2", 1.0), ("mpa", 1e3), ("bar|bars", 100.0), ("psi", 6.894757293168)),
    "density": _units(("kg/m3|g/l|g/liter|g/litre", 1.0), ("t/m3|g/cm3|g/cc|g/ml|kg/l|tonnes/m3", 1e3), ("mg/l|g/m3|ppm", 1e-3),
                      ("lb/ft3|lbs/ft3", 16.01846337396)),
    "time": {f"{k}{tail}": v for tail in ("", " ago", " old", " bp", " cal bp") for k, v in _units(
        ("y|yr|yrs|year|years|a|cal yr|cal yrs|cal years", 1.0), ("ka|kya|kyr|kyrs|ky", 1e3), ("ma|mya|myr", 1e6), ("decade|decades", 10.0),
        ("century|centuries", 100.0), ("millennium|millennia", 1e3)).items()} | {"bp": 1.0, "cal bp": 1.0},
    "diffusivity": {f"{a}/{t}": v * f for a, v in (("m2", 1.0), ("cm2", 1e-4), ("mm2", 1e-6))
                    for t, f in (("yr", 1.0), ("y", 1.0), ("a", 1.0), ("year", 1.0), ("ka", 1e-3), ("s", 31557600.0), ("sec", 31557600.0))},
    "velocity": _units(("m/s|m/sec|m/second", 1.0), ("km/s|km/sec|km/second", 1e3), ("ft/s|ft/sec", 0.3048)),
    "angle": _units(("°|deg|degs|degree|degrees", 1.0), ("rad|rads|radian|radians", 180 / math.pi)),
    "temperature": {f"{mark}{k}": v for mark in ("", "°", "° ", "deg ", "degrees ", "degree ") for k, v in {
        **_units(("c|celsius|centigrade", (1.0, 0.0))), **_units(("k|kelvin", (1.0, -273.15))), **_units(("f|fahrenheit", (5 / 9, -160 / 9)))}.items()}
    | _units(("°|deg|degrees", (1.0, 0.0))),
}
# Words that can follow a figure without being its unit.
_PLAIN_WORDS = set("approx approximately about around circa est estimated estimate total each avg average mean max maximum min minimum or per for at of to "
                   "and below above deep high tall wide long thick across on with from if is was are were roughly nearly some overall combined only "
                   "measured calculated assumed reported stated given using by along near over under".split())
_PER_ITEM = re.compile(r"\s*(?:/|\bper\b)\s*(?:persons?|haulers?|man|men|workers?|labou?rers?|heads?|blocks?|stones?|each|pieces?|capita)\b")
_SPAN = re.compile(rf"({_NUM})\s*([a-z°\"'″′%][a-z°0-9/ ]{{0,24}}?)??\s*(?:-|–|—|\bto\b|\band\b|\.\.)\s*({_NUM})")
_SIDE_UNIT = "|".join(sorted(_LETTERS, key=len, reverse=True))
_FACTOR = rf"(\d+\.?\d*|\.\d+)\s*((?:{_SIDE_UNIT})(?![a-wyz0-9])|[\"'″′])?"
_PRODUCT = re.compile(rf"{_FACTOR}\s*(?:x|×|\*|\bby\b)\s*{_FACTOR}(?:\s*(?:x|×|\*|\bby\b)\s*{_FACTOR})?(?P<rest>.*)")


def _unit_text(s: str) -> str:
    """Units in one spelling: '60 µm' as um, 'kg/m³' as kg/m3, 'square metres' as metres2, 'mm per rev' as mm/rev."""
    s = re.sub(r"(?<=\d)(\s*)MN\b", r"\1meganewton", s)  # before lowering: mN and mg are other units
    s = re.sub(r"(?<=\d)(\s*)Mg\b", r"\1t", s).lower()
    s = s.translate(str.maketrans("µμ²³", "uu23")).replace("^", "").replace("**", "")
    s = re.sub(r"([a-z])[ ·]?(k?m|cm|mm)-([123])\b", r"\1/\2\3", s)
    s = re.sub(r"\b(?:square|sq\.?)\s*([a-z]+)", r"\g<1>2", s)
    s = re.sub(r"\b(?:cubic|cu\.?)\s*([a-z]+)", r"\g<1>3", s)
    s = re.sub(rf"(?<=[\w%°])\s*(?:±|\+/-)\s*{_NUM}", "", s)
    return re.sub(r"\s*(?:/|\bper\b)\s*(?=[a-z])", "/", _PER_ITEM.sub("", s))


def _unit_after(rest: str, kind: str):
    """(size, text after the unit, unknown word) for whatever follows a figure; all None or empty when nothing there is a unit."""
    r = rest.lstrip()
    units = _UNITS[kind]
    for name in sorted((n for n in units if r.startswith(n)), key=len, reverse=True):
        if not (name[-1].isalnum() and re.match(r"[a-z0-9/]", r[len(name):])):
            return units[name], r[len(name):], None
    m = re.match(r"[a-z°%\"'/][^\s,;()]*", r)
    if not m or m.group(0).rstrip(".:") in _PLAIN_WORDS:
        return None, r, None
    return None, r, m.group(0).rstrip(".:")


def _measure(v, kind: str, unit: str):
    """(range, problem, had_unit): a figure in the field's own unit. A plain number is taken as it stands, a unit beside the number
    is converted, and a unit the app doesn't know is a problem (a sentence ending) rather than a guess."""
    own, seen, problem = _UNITS[kind][unit], [], []

    def convert(x, size):
        if size is None or size == own:
            return x
        if isinstance(size, tuple):
            return x * size[0] + size[1]
        return x * size / own

    def product(m):
        n = [float(x) for x in (m.group(1), m.group(3), m.group(5)) if x]
        names = [m.group(2), m.group(4), m.group(6)][:len(n)]
        size, _, unknown = _unit_after((names[-1] or "") + m.group("rest"), kind)
        if len(n) != {"area": 2, "volume": 3}.get(kind):
            return problem.append("isn't a single figure")
        total = math.prod(n)
        if size is None:
            sides = {x for x in names if x}
            if unknown and unknown not in _LENGTH:
                return problem.append(f"has a unit the app doesn't know ('{unknown[:20]}'), so it wasn't used")
            if len(sides) > 1 and None in names:
                return problem.append("mixes two units, so it wasn't used")
            if sides:  # '10 x 2 x 2 m' gives its unit once for every side
                size = math.prod(_LENGTH[x or next(iter(sides))] for x in names)
        if size is not None:
            seen.append(size)
        x = _finite(convert(total, size))
        return None if x is None else (x, x)

    def read_text(text):
        s = _unit_text(_number_text(text))
        m = _PRODUCT.search(s)
        if m:
            return product(m)
        for m in _SPAN.finditer(s):
            size, left, unknown = _unit_after(m.group(2) or "", kind)
            if not left.strip() and not unknown:
                first, numbers = size, (m.group(1), m.group(3))
                break
        else:
            m = _NUM_RE.search(s)
            if not m:
                return None
            first, numbers = None, (m.group(0),)
        size, left, unknown = _unit_after(s[m.end():], kind)
        if unknown:
            return problem.append(f"has a unit the app doesn't know ('{unknown[:20]}'), so it wasn't used")
        if size is not None and re.match(rf"\s*(?:and\s*)?{_NUM}\s*[a-z\"'″′]", left):
            return problem.append("mixes two units, so it wasn't used")
        first, size = first if first is not None else size, size if size is not None else first
        seen.extend(x for x in (size,) if x is not None)
        got = [_finite(convert(_finite(x), u)) if _finite(x) is not None else None for x, u in zip(numbers, (first, size))]
        return None if None in got else (min(got), max(got))

    got = _range(v, read_text)
    return (None if problem else got), (problem[0] if problem else None), bool(seen)


def _mid(r):
    return None if r is None else (r[0] + r[1]) / 2


def degrees(v):
    """An angle in degrees from a number or text such as '45', '45°' or '45 deg'; None if it can't be read."""
    return _mid(_measure(v, "angle", "deg")[0])


def _slope(v, percent: bool):
    """(degrees, problem) from an angle in degrees, a grade in percent ('10%', or a plain number in a percent field) or a ratio ('1:10', '1 in 10')."""
    if isinstance(v, str):
        s = _number_text(v)
        s = v = re.sub(r"\([^)]*\)", " ", s).strip() or s  # '5° (8.7%)' says the same thing twice
        m = re.search(rf"({_NUM})\s*(?::|/|\bin\b)\s*({_NUM})", s)
        if m and _finite(m.group(1)) is not None and _finite(m.group(2)):
            return math.degrees(math.atan(_finite(m.group(1)) / _finite(m.group(2)))), None
        if re.match(rf"\D*?{_NUM}(?:\s*(?:-|–|—|to|and)\s*{_NUM})?\s*%", s):
            x = _num(s)
            return (None if x is None else math.degrees(math.atan(x))), None
    r, why, had_unit = _measure(v, "angle", "deg")
    x = _mid(r)
    return (math.degrees(math.atan(x / 100)) if x is not None and percent and not had_unit else x), why


def _sig(x, n: int = 6):
    """Round to n significant figures; None for anything non-finite."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if not isinstance(x, float) or not math.isfinite(x):
        return None
    if x == 0:
        return 0.0
    return round(x, n - 1 - int(math.floor(math.log10(abs(x)))))


def _pair(r):
    return None if r is None else [_sig(r[0]), _sig(r[1])]


def _fmt(x) -> str:
    if x is None:
        return "?"
    a = abs(x)
    if a >= 1e13:
        return f"{x:.3g}"
    if a >= 100:
        return f"{x:,.0f}"
    if a >= 1:
        return f"{x:,.2f}".rstrip("0").rstrip(".")
    return "0" if a == 0 else f"{x:.3g}"


def _fmt_range(r, unit: str = "") -> str:
    return f"{_fmt(r[0])}{unit}" if r[0] == r[1] else f"{_fmt(r[0])} to {_fmt(r[1])}{unit}"


def _compare(claimed, computed) -> dict:
    """Where a claimed figure (or range) sits against the app's range; flagged when more than 25% outside it."""
    clo, chi = claimed
    lo, hi = computed
    if chi >= lo and clo <= hi:
        status, off = "within", 0.0
    elif chi < lo:
        off = (lo - chi) / abs(lo) if lo else 0.0
        status = "below" if chi < lo * (1 - TOLERANCE) else "near"
    else:
        off = (clo - hi) / abs(hi) if hi else 1.0
        status = "above" if clo > hi * (1 + TOLERANCE) or hi == 0 else "near"
    return {"claimed": _sig(clo) if clo == chi else [_sig(clo), _sig(chi)], "computed": [_sig(lo), _sig(hi)],
            "status": status, "off_by_fraction": _sig(off, 3), "flagged": status in ("below", "above")}


def _flag_issue(who: str, field: str, claimed, computed, c: dict, unit: str, issues: list, against: str = "the app's"):
    if c["flagged"]:
        what = "figure" if computed[0] == computed[1] else "range"
        issues.append(f"{who}{field} {_fmt_range(claimed)} is {round(c['off_by_fraction'] * 100)}% {c['status']} "
                      f"{against} {what} of {_fmt_range(computed, unit)}.")


def _claim(d, keys, computed, who: str, issues: list, unit: str = "", kilo=(), kind: str | None = None, units=(None, None), against: str = "the app's"):
    """Compare whichever of keys the skill used with the app's range, as (key, comparison); an issue if it's flagged.
    Keys listed in kilo are in thousands (kN, t) and scaled to the app's unit. With a kind, units are the unit of the plain keys and
    of the kilo keys, and a unit written beside the figure is converted."""
    if computed is None or computed[0] is None:
        return None, None
    k, v = _pick(d, *keys)
    if k is None:
        return None, None
    r, why, _ = _measure(v, kind, units[1] if k in kilo else units[0]) if kind else (_range(v), None, False)
    if r is None:
        why = why or "isn't a number the app could compare"
        issues.append(f"{who}{k} {_shown(v)} {why}.")
        return k, None
    if k in kilo:
        r = (r[0] * 1000, r[1] * 1000)
    c = _compare(r, computed)
    _flag_issue(who, k, r, computed, c, unit, issues, against)
    return k, c


def _positive(d, keys, who: str, issues: list, what: str, kind: str, unit: str):
    k, v = _pick(d, *keys)
    if k is None:
        return None, None
    r, why, _ = _measure(v, kind, unit)
    x = _mid(r)
    if x is None or x <= 0:
        why = why or f"isn't a usable {what}"
        issues.append(f"{who}{k} {_shown(v)} {why}.")
        return k, None
    return k, x


def _fraction(d, keys, default, who: str, issues: list, assumed: list):
    k, v = _pick(d, *keys)
    if k is None:
        assumed.append(f"{keys[0]} {default} (default)")
        return default
    x = _num(v)
    if x is None or x <= 0:
        issues.append(f"{who}{k} {_shown(v)} isn't a usable fraction; the app used {default}.")
        return default
    if x > 1:
        if x <= 100:
            issues.append(f"{who}{k} {_fmt(x)} was read as {_fmt(x)}%.")
            return x / 100
        issues.append(f"{who}{k} {_fmt(x)} is above 1; clamped to 1.")
        return 1.0
    return x


# ---------------------------------------------------------------- 1. megalithic-engineering-calculator
MASS_T_KEYS = ("mass_t", "mass_tonnes", "tonnage", "tonnage_t", "weight_t", "mass_metric_t")
MASS_KG_KEYS = ("mass_kg", "weight_kg")
MASS_BARE_KEYS = ("mass", "weight")
VOLUME_KEYS = ("volume_m3", "volume", "vol_m3")
DENSITY_KEYS = ("density_g_cm3", "density_kg_m3", "density", "specific_gravity")
MATERIAL_KEYS = ("material", "stone", "rock", "lithology", "rock_type")
INCLINE_KEYS = ("incline_deg", "incline", "slope_deg", "slope", "grade_deg", "theta_deg", "theta", "angle_deg", "ramp_angle_deg")
GRADE_PCT_KEYS = ("grade_percent", "grade_pct", "slope_percent", "gradient_percent")
MU_KEYS = ("mu", "friction_coefficient", "coefficient_of_friction", "friction", "mu_range")
SURFACE_KEYS = ("surface", "terrain", "medium", "track", "transport_surface", "sled_surface", "transport_method", "method")
PULL_KEYS = ("pull_per_person_n", "pull_per_person", "pull_n_per_person", "force_per_person_n", "pull_per_hauler_n", "per_hauler_n")
CREW_KEYS = ("claimed_crew", "crew", "crew_size", "haulers", "hauler_count", "haulers_required", "workers", "laborers", "labourers",
             "manpower", "men")
FORCE_KEYS = ("claimed_force_n", "force_n", "pull_force_n", "pulling_force_n", "f_pull_n", "f_pull", "pulling_force", "force",
              "claimed_force_kn", "force_kn", "pull_force_kn", "pulling_force_kn", "f_pull_kn")
FORCE_KN_KEYS = ("claimed_force_kn", "force_kn", "pull_force_kn", "pulling_force_kn", "f_pull_kn")
AREA_KEYS = ("contact_area_m2", "contact_area", "footprint_m2", "sled_area_m2", "bearing_area_m2", "base_area_m2")
PRESSURE_KEYS = ("claimed_pressure_kpa", "contact_pressure_kpa", "ground_pressure_kpa", "bearing_pressure_kpa", "pressure_kpa")
ALTITUDE_KEYS = ("altitude_m", "elevation_m", "altitude")
REMOVED_CM3_KEYS = ("granite_removed_cm3", "stone_removed_cm3", "hard_stone_removed_cm3", "removed_cm3", "volume_removed_cm3",
                    "removed_volume_cm3")
REMOVED_M3_KEYS = ("granite_removed_m3", "stone_removed_m3", "removed_m3", "volume_removed_m3")
COPPER_KEYS = ("claimed_copper_loss_kg", "copper_loss_kg", "copper_kg", "copper_consumed_kg", "copper_wear_kg", "copper_loss")
CHARCOAL_KEYS = ("claimed_charcoal_kg", "charcoal_kg", "charcoal")
LABEL_KEYS = ("label", "name", "id", "block", "block_id")
BLOCK_LIST_KEYS = ("blocks", "stones", "megaliths", "monoliths")
TOOL_WEAR_KEYS = ("tool_wear", "copper_wear", "metal_loss", "consumable_tool_loss")
BLOCK_INPUT_KEYS = set(MASS_T_KEYS + MASS_KG_KEYS + MASS_BARE_KEYS + VOLUME_KEYS + DENSITY_KEYS + MATERIAL_KEYS + INCLINE_KEYS
                       + GRADE_PCT_KEYS + MU_KEYS + SURFACE_KEYS + PULL_KEYS + AREA_KEYS + ALTITUDE_KEYS + REMOVED_CM3_KEYS
                       + REMOVED_M3_KEYS + LABEL_KEYS)
BLOCK_CLAIM_KEYS = set(CREW_KEYS + FORCE_KEYS + PRESSURE_KEYS + COPPER_KEYS + CHARCOAL_KEYS)

ENGINEERING_ASSUMPTIONS = (
    f"g = {G} m/s².",
    "Pulling force F = m g (sin θ + μ cos θ), low with the low μ and high with the high μ.",
    f"Each hauler pulls {PULL_N[0]:.0f} to {PULL_N[1]:.0f} N unless the skill gave pull_per_person_n: a working value for hauling all day. Crews are rounded up "
    "(low = low force / strongest pull, high = high force / weakest pull).",
    f"Short pulls with rests are also worked out at {SHORT_PULL_N:.0f} N each. That is what the 1994 Stonehenge trial implies (130 people, 40 t, 1 in 20, greased rails), "
    "so it isn't independent proof that the trial fits.",
    "Friction depends on the ground. Where the answer says 'a working value', no measurement was found behind it.",
    "A volume with a named material uses the midpoint of a density range: the stone's own published tests when the quarry or monument is named and tested, "
    "or else the skill's range for granite, limestone, andesite or basalt.",
    f"Contact pressure = m g cos θ / contact area, against the skill's {WET_SOIL_KPA:.0f} kPa wet-soil threshold, a rough working value.",
    f"Copper loss: 1 cm³ of copper per {GRANITE_PER_CU[0]} to {GRANITE_PER_CU[1]} cm³ of granite removed (loose quartz slurry), "
    f"at {CU_G_CM3} g/cm³; charcoal {CHARCOAL_PER_KG_CU[0]:.0f} to {CHARCOAL_PER_KG_CU[1]:.0f} kg per kg of refined copper. Both ranges are assumed: no source was found for them.",
    f"A claimed figure is flagged when it is more than {TOLERANCE:.0%} outside the app's range.",
)


def _material(text):
    s = (text or "").lower()
    return next((m for m in DENSITY_G_CM3 if m in s), None)


def _stone_density(text, mat):
    """(range in g/cm³, whose it is) for a named stone: its own tests, then the skill's range for its kind, then its relatives'."""
    stone, words = materials.named(text)
    if mat and (materials.unsure(text) or stone and mat not in words):
        mat = None  # the word stands for something else in the phrase: a quarry nearby, or one of two stones
    own = materials.value(stone["id"], "bulk_density") if stone else None
    note = "" if own is None or own["checked"] else ", not re-checked yet"
    if own and not own["estimate"]:
        return (own["low"], own["high"]), f"{stone['name']} (published tests{note})"
    if mat:
        return DENSITY_G_CM3[mat], mat
    if own:
        return (own["low"], own["high"]), f"{stone['name']} ({own['label'][0].lower()}{own['label'][1:]}{note})"
    return None, None


def _surface(text):
    s = (text or "").lower()
    has = lambda *words: any(w in s for w in words)  # noqa: E731
    wet = re.search(r"(?<!not )(?<!never )(?<!no )(?<!without )\b(?:wet|damp|moist)", s)
    if has("mud", "silt"):
        return MUD
    if has("roller", "rail", "sleeper", "wooden track", "timber track"):
        return TRACKS
    if wet:
        return DAMP_SAND if "sand" in s else MUD
    if has("track"):
        return TRACKS
    return DRY_SAND if has("sand", "soil", "dry", "earth", "ground") else None


def _copper(d: dict, who: str, issues: list, material: str | None = None):
    """Copper consumed and charcoal burned to cut the stone volume the skill gives, with any claimed figures compared."""
    k, removed = _positive(d, REMOVED_CM3_KEYS, who, issues, "volume removed", "volume", "cm3")
    if k is None:
        k, removed = _positive(d, REMOVED_M3_KEYS, who, issues, "volume removed", "volume", "m3")
        removed = None if removed is None else removed * 1e6
    if removed is None:
        return None
    cu_cm3 = (removed / GRANITE_PER_CU[1], removed / GRANITE_PER_CU[0])
    cu_kg = (cu_cm3[0] * CU_G_CM3 / 1000, cu_cm3[1] * CU_G_CM3 / 1000)
    charcoal = (cu_kg[0] * CHARCOAL_PER_KG_CU[0], cu_kg[1] * CHARCOAL_PER_KG_CU[1])
    out = {"removed_cm3": _sig(removed), "copper_cm3": _pair(cu_cm3), "copper_loss_kg": _pair(cu_kg), "charcoal_kg": _pair(charcoal),
           "claimed": {}, "flags": [], "assumed": [COPPER_ASSUMED]}
    sourced = (cu_kg[0] * CHARCOAL_SOURCED[0], cu_kg[1] * CHARCOAL_SOURCED[1])
    out["assumed"].append(f"charcoal {CHARCOAL_PER_KG_CU[0]:.0f} to {CHARCOAL_PER_KG_CU[1]:.0f} kg for each kg of copper: {NO_SOURCE}. A Penn Museum article gives "
                          f"{CHARCOAL_SOURCED[0]:.0f} to {CHARCOAL_SOURCED[1]:.0f}, which would be {_fmt_range(sourced)} kg here")
    if material == "limestone":
        out["flags"].append("The 3.7 to 4.7 copper ratio is for granite and other Mohs 6-7 stone; this is limestone (Mohs 3-4), "
                            "so the copper figure overstates the wear.")
    for keys, rng in ((COPPER_KEYS, cu_kg), (CHARCOAL_KEYS, (charcoal[0], sourced[1]))):  # charcoal is judged by both ranges together
        ck, c = _claim(d, keys, rng, who, issues, " kg", kind="mass", units=("kg", None), against="the app's assumed")
        if c:
            out["claimed"][ck] = c
    return out


def _block(raw: dict, i: int, where: str, issues: list) -> tuple[dict, dict]:
    """(clean inputs for the payload, the block's row in the check)."""
    b = _keys(raw)
    given = _text(_pick(b, *LABEL_KEYS)[1], 200)
    label = given or f"Block {i + 1}"
    name = f"block '{given}'" if given else f"block {i + 1}"
    who = f"{where} {name} " if where else f"{name[0].upper()}{name[1:]} "
    assumed, flags, claimed = [], [], {}
    material = _text(_pick(b, *MATERIAL_KEYS)[1], 200)
    mat = _material(material)

    density, density_range = None, None
    dk, dv = _pick(b, *DENSITY_KEYS)
    if dk is not None:
        r, why, had_unit = _measure(dv, "density", "g/cm3")
        x = _mid(r)
        if x is None or x <= 0:
            why = why or "isn't a usable density"
            issues.append(f"{who}{dk} {_shown(dv)} {why}.")
        else:
            if not had_unit and dk == "density_kg_m3" and x < 20:
                assumed.append(f"{dk} {_fmt(x)} read as g/cm³")
            elif not had_unit and (dk == "density_kg_m3" or x > 100):
                x /= 1000
            density, density_range = x, (x, x)
    if density is None and material:
        density_range, name = _stone_density(material, mat)
        if ask := materials.unsure(material):
            issues.append(f"{who}{ask[0].lower()}{ask[1:]}")
        if density_range:
            density = sum(density_range) / 2
            assumed.append(f"density {_fmt_range(density_range)} g/cm³ for {name}" + ("" if density_range[0] == density_range[1] else f"; the midpoint {_fmt(density)} was used"))
    _, volume = _positive(b, VOLUME_KEYS, who, issues, "volume", "volume", "m3")

    mass_t, mass_source = None, None
    for keys, scale, unit in ((MASS_T_KEYS, 1.0, "t"), (MASS_KG_KEYS, 0.001, "kg")):
        k, x = _positive(b, keys, who, issues, "mass", "mass", unit)
        if x is not None:
            mass_t, mass_source = x * scale, k
            break
    if mass_t is None:
        k, x = _positive(b, MASS_BARE_KEYS, who, issues, "mass", "mass", "t")
        if x is not None:
            mass_t, mass_source = x, k
            if not _measure(b[k], "mass", "t")[2]:
                assumed.append(f"{k} {_fmt(x)} read as tonnes")
    mass_range = None
    if volume and density_range:
        mass_range = (volume * density_range[0], volume * density_range[1])
        if mass_t is None:
            mass_t, mass_source = volume * density, "volume × density"
        else:
            c = _compare((mass_t, mass_t), mass_range)
            claimed[mass_source] = c
            _flag_issue(who, mass_source, (mass_t, mass_t), mass_range, c, " t", issues, against="volume × density's")
    elif volume and mass_t is None:
        issues.append(f"{who}gives a volume but no density_g_cm3 or known material (see /api/materials for the stones on file), "
                      "so its mass couldn't be computed.")
    if mass_t is None and not volume:
        issues.append(f"{who}has no mass_t, mass_kg, or volume_m3 with a density or material, so its forces weren't computed.")

    theta = None
    k, v = _pick(b, *INCLINE_KEYS)
    percent = k is None
    if percent:
        k, v = _pick(b, *GRADE_PCT_KEYS)
    if k is not None:
        theta, why = _slope(v, percent)
        if theta is None:
            why = why or "isn't a usable angle"
            issues.append(f"{who}{k} {_shown(v)} {why}; the app assumed level ground.")
        elif percent and _num(v) is not None and not isinstance(v, str):
            assumed.append(f"{k} {_fmt(_num(v))}% converted to {_fmt(theta)}°")
        elif isinstance(v, str) and theta != _num(v):
            assumed.append(f"{k} {_text(v, 60)} converted to {_fmt(theta)}°")
    if theta is None:
        theta = 0.0
        assumed.append("incline 0° (level ground)")
    elif abs(theta) > 90:
        issues.append(f"{who}incline {_fmt(theta)}° is outside -90 to 90; clamped.")
        theta = max(-90.0, min(90.0, theta))

    mu, mu_source = None, None
    sk, sv = _pick(b, *SURFACE_KEYS)
    surface = _text(sv, 200) if sk else None
    mk, mv = _pick(b, *MU_KEYS)
    if mk is not None:
        mu = _range(mv)
        if mu is None and isinstance(mv, str):
            surface = surface or _text(mv, 200)  # "friction": "wet mud"
        elif mu is None:
            issues.append(f"{who}{mk} {_shown(mv)} isn't a usable friction coefficient.")
        else:
            if mu[0] < 0 or mu[1] > 1:
                issues.append(f"{who}{mk} {_fmt_range(mu)} is outside 0 to 1; clamped.")
                mu = (max(0.0, min(1.0, mu[0])), max(0.0, min(1.0, mu[1])))
            mu_source = mk
    case = _surface(surface) if surface else None
    if case and mu is None:
        mu, mu_source = case[1], f"surface '{surface}' ({case[0]})"
        assumed.append(f"friction {_fmt_range(mu)} for {case[0]}: {case[2]}")
    elif case:
        c = _compare(mu, case[1])
        claimed[mk] = c
        _flag_issue(who, mk, mu, case[1], c, "", issues, against=f"the app's {case[0]}")
    elif surface and mu is None:
        issues.append(f"{who}surface '{surface[:80]}' isn't one of the skill's friction cases (dry sand or soil, damp sand, wet mud or silt, "
                      "rollers or tracks), so the app assumed dry sand or soil.")
    if mu is None:
        mu, mu_source = DEFAULT_SURFACE[1], f"assumed {DEFAULT_SURFACE[0]}"
        if not surface:
            issues.append(f"{who}gives neither mu nor a surface, so the app assumed dry sand or soil (mu 0.35 to 0.50).")

    pull = PULL_N
    pk, pv = _pick(b, *PULL_KEYS)
    if pk is not None:
        r, why, _ = _measure(pv, "force", "n")
        if r is None or r[0] <= 0:
            why = why or "isn't a usable pull per person"
            issues.append(f"{who}{pk} {_shown(pv)} {why}; the app used 150 to 200 N.")
        else:
            pull = r
    else:
        assumed.append("150 to 200 N per hauler, a working value for hauling all day")
    _, area = _positive(b, AREA_KEYS, who, issues, "contact area", "area", "m2")
    _, altitude = _positive(b, ALTITUDE_KEYS, who, issues, "altitude", "length", "m")

    computed = {"mass_t": _sig(mass_t), "mass_range_t": _pair(mass_range), "force_n": None, "crew": None, "crew_short_pull": None,
                "contact_pressure_kpa": None, "wet_soil_threshold_kpa": WET_SOIL_KPA, "exceeds_wet_soil_threshold": None, "copper": None}
    if mass_t is not None:
        m = mass_t * 1000
        s, c = math.sin(math.radians(theta)), math.cos(math.radians(theta))
        f_lo, f_hi = sorted((m * G * (s + mu[0] * c), m * G * (s + mu[1] * c)))
        if f_lo < 0:
            flags.append("On this downhill grade the block would slide on its own at the lower friction; that force is shown as 0.")
        force = (max(0.0, f_lo), max(0.0, f_hi))
        crew = (math.ceil(force[0] / pull[1]), math.ceil(force[1] / pull[0]))
        short = None if pk is not None else (math.ceil(force[0] / SHORT_PULL_N), math.ceil(force[1] / SHORT_PULL_N))
        computed.update(force_n=_pair(force), crew=list(crew), crew_short_pull=short and list(short))
        for keys, rng, unit, kilo, kind in ((CREW_KEYS, crew, " haulers", (), None), (FORCE_KEYS, force, " N", FORCE_KN_KEYS, "force")):
            told = len(issues)
            ck, cmp_ = _claim(b, keys, rng, who, issues, unit, kilo, kind, ("n", "kn"))
            if cmp_ and keys is CREW_KEYS and cmp_["status"] == "below" and short and (again := _compare(_range(b[ck]), short))["off_by_fraction"] <= 0.05 and again["status"] != "above":
                del issues[told:]  # too few for hauling all day, but not for a short pull with rests
                cmp_ = {**again, "status": "short pull", "note": f"a short pull with rests, at about {SHORT_PULL_N:.0f} N each"}
            if cmp_:
                claimed[ck] = cmp_
        if area:
            p = m * G * c / area / 1000
            computed.update(contact_pressure_kpa=_sig(p), exceeds_wet_soil_threshold=p > WET_SOIL_KPA)
            if p > WET_SOIL_KPA:
                flags.append(f"Contact pressure {_fmt(p)} kPa exceeds the skill's {WET_SOIL_KPA:.0f} kPa wet-soil threshold, a rough working value; "
                             "check the soil's own strength, because a sled may dig in however many rollers it has.")
            ck, cmp_ = _claim(b, PRESSURE_KEYS, (p, p), who, issues, " kPa", kind="pressure", units=("kpa", None))
            if cmp_:
                claimed[ck] = cmp_
    if altitude and altitude >= HIGH_ALTITUDE_M:
        flags.append(f"At {_fmt(altitude)} m the skill says to derate the per-hauler pull; the crew figures here are not derated.")
    copper = _copper(b, who, issues, mat)
    if copper:
        claimed.update(copper.pop("claimed"))
        flags.extend(copper.pop("flags"))
        assumed.extend(copper.pop("assumed"))
        computed["copper"] = copper

    inputs = {"label": label, "material": material, "mass_t": _sig(mass_t), "mass_source": mass_source, "volume_m3": _sig(volume),
              "density_g_cm3": _sig(density), "density_range_g_cm3": _pair(density_range), "incline_deg": _sig(theta),
              "mu": _pair(mu), "mu_source": mu_source, "surface": surface, "pull_per_person_n": _pair(pull),
              "contact_area_m2": _sig(area), "altitude_m": _sig(altitude), "removed_cm3": copper["removed_cm3"] if copper else None}
    row = {"label": label, "inputs": inputs, "assumed": assumed, "computed": computed, "claimed": claimed, "flags": flags}
    clean = {k: v for k, v in inputs.items() if v is not None}
    clean.update(_extras(b, BLOCK_INPUT_KEYS, (200, 6000)))
    return clean, row


MEMBER_LISTS = {"members": None, "beams": "beam", "lintels": "beam", "columns": "column", "pillars": "column"}
SPAN_KEYS = ("span_m", "clear_span_m", "span")
DEEP_KEYS = ("depth_m", "thickness_m", "depth", "thickness")
WIDE_KEYS = ("width_m", "breadth_m", "width")
TALL_KEYS = ("height_m", "height")
FOOT_KEYS = ("area_m2", "base_area_m2", "section_area_m2", "area")
LOAD_KEYS = ("load_t", "carried_t", "load")
MEMBER_KEYS = set(LABEL_KEYS + MATERIAL_KEYS + DENSITY_KEYS + SPAN_KEYS + DEEP_KEYS + WIDE_KEYS + TALL_KEYS + FOOT_KEYS + LOAD_KEYS + ("type", "kind"))
MEMBER_ASSUMPTIONS = (
    "Beam: it rests on two supports and its load is spread evenly; greatest bending stress = 3 ρ g L² / 4 h, plus 3 P L / 4 b h² for the load.",
    "Column: pressure at its foot = ρ g H, plus the load over its area. Buckling isn't checked.",
    "Where no bending test is on file, a pulling test (the stone split in tension) stands in and is named as such. Stone usually takes somewhat more in bending.",
    "Strengths come from small test pieces without cracks. Large blocks are usually weaker, so a comfortable margin matters more than a narrow pass.",
)


def _member(raw: dict, i: int, kind: str | None, where: str, issues: list) -> tuple[dict, dict] | None:
    """A beam or column against its stone's strength, dry and soaked."""
    b = _keys(raw)
    label = _text(_pick(b, *LABEL_KEYS)[1], 200) or f"Member {i + 1}"
    who = f"{where} member '{label}' " if where else f"Member '{label}' "
    kind = kind or ("column" if re.search(r"col|pillar|pier|post", str(_pick(b, "type", "kind")[1]), re.I) else "beam" if _pick(b, "type", "kind")[0] or _pick(b, *SPAN_KEYS)[0] else "column")
    material, stone = _text(_pick(b, *MATERIAL_KEYS)[1], 200), None
    stone = materials.find(material)
    if ask := materials.unsure(material):
        issues.append(f"{who}{ask[0].lower()}{ask[1:]}")
    _, given = _positive(b, DENSITY_KEYS, who, issues, "density", "density", "g/cm3")
    if given and given > 100:
        given /= 1000
    density, name = ((given, given), "the density given") if given else _stone_density(material, _material(material))
    def size(keys, what, unit="m", dim="length"):
        return _positive(b, keys, who, issues, what, dim, unit)[1]
    load = size(LOAD_KEYS, "load", "t", "mass")
    if kind == "beam":
        dims = {"span_m": size(SPAN_KEYS, "span"), "depth_m": size(DEEP_KEYS, "depth"), "width_m": size(WIDE_KEYS, "width")}
        needed = [dims["span_m"], dims["depth_m"]]
    else:
        dims = {"height_m": size(TALL_KEYS, "height"), "area_m2": size(FOOT_KEYS, "area", "m2", "area")}
        needed = [dims["height_m"]]
    if None in needed or not density:
        issues.append(f"{who}needs {'span_m and depth_m' if kind == 'beam' else 'height_m'} and a density_g_cm3 or a stone the app knows, so its stress wasn't computed.")
        return None
    if load and not dims.get("width_m" if kind == "beam" else "area_m2"):
        issues.append(f"{who}has a load but no {'width_m' if kind == 'beam' else 'area_m2'}, so only its own weight was counted.")
        load = None
    s = materials.beam(dims["span_m"], dims["depth_m"], density, dims["width_m"], load) if kind == "beam" else materials.column(dims["height_m"], density, dims["area_m2"], load)
    stress, computed, flags = (s["low"], s["high"]), {"stress_mpa": _pair((s["low"], s["high"]))}, []
    if not all(math.isfinite(x) for x in stress):
        issues.append(f"{who}gives sizes too large to work with.")
        return None
    for state in ("dry", "wet"):
        strong = materials.strength(stone["id"], "bend" if kind == "beam" else "crush", wet=state == "wet") if stone else None
        computed[state] = {"verdict": materials.verdict(stress, strong), "strength_mpa": _pair((strong["low"], strong["high"])) if strong else None,
                           "label": strong and strong["label"], "test": strong and strong["test"], "stones": strong["names"] if strong else [], "checked": bool(strong and strong["checked"]),
                           "times_stress": _pair((strong["low"] / stress[1], strong["high"] / stress[0])) if strong and stress[0] > 0 else None}
    if computed["wet"]["verdict"] == "fails" and computed["dry"]["verdict"] != "fails":
        flags.append("Dry, this stone could carry the stress; soaked, it couldn't.")
    inputs = {"label": label, "type": kind, "material": material, "stone": stone and stone["name"], "density_g_cm3": _pair(density), **{k: _sig(v) for k, v in dims.items()}, "load_t": _sig(load)}
    clean = {k: v for k, v in inputs.items() if v is not None}
    clean.update(_extras(b, MEMBER_KEYS, (200, 4000)))
    return clean, {"label": label, "inputs": inputs, "assumed": [f"density {_fmt_range(density)} g/cm³ for {name}"], "computed": computed, "flags": flags}


def _looks_like_block(d: dict) -> bool:
    return any(not _empty(d.get(k)) for k in MASS_T_KEYS + MASS_KG_KEYS + MASS_BARE_KEYS + VOLUME_KEYS)


def _engineering(obj, issues: list, where: str = "") -> tuple[dict, list]:
    d = _flatten(_keys(obj), "engineering_physics")
    k, raw = _pick(d, *BLOCK_LIST_KEYS)
    single = k is None and _looks_like_block(d)
    blocks = _list([d] if single else raw, _p(where, k or "blocks")[:-1], issues)
    member_lists = [k for k in MEMBER_LISTS if isinstance(d.get(k), dict) or isinstance(d.get(k), list) and any(isinstance(m, dict) for m in d[k])]
    skip = set(BLOCK_LIST_KEYS) | set(member_lists) | set(TOOL_WEAR_KEYS) | {"engineering_physics"} | (BLOCK_INPUT_KEYS | BLOCK_CLAIM_KEYS if single else set())
    payload, rows = _extras(d, skip), []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            issues.append(f"{_p(where)}{k or 'blocks'} entry {i + 1} isn't an object; skipped.")
            continue
        clean, row = _block(b, i, where, issues)
        payload.setdefault("blocks", []).append(clean)
        rows.append(row)
    members = []
    for mk in member_lists:
        for i, m in enumerate(_list(d[mk], f"{_p(where)}{mk}", issues)):
            if not isinstance(m, dict):
                issues.append(f"{_p(where)}{mk} entry {i + 1} isn't an object; skipped.")
                continue
            done = _member(m, i, MEMBER_LISTS[mk], where, issues)
            payload.setdefault("members", []).append(done[0] if done else _bounded(m, [200, 4000]))
            if done:
                members.append(done[1])
    tk, tw = _pick(d, *TOOL_WEAR_KEYS)
    tool_wear = None
    if isinstance(tw, dict):
        tool_wear = _copper(_keys(tw), _p(where, tk), issues)
        payload[tk] = _bounded(tw, [200, 8000])
    elif not single:
        tool_wear = _copper(d, _p(where), issues)
    if not rows and not tool_wear and not members:
        issues.append(f"{where or 'The analysis'} has no blocks the app could recompute; give blocks with mass_t (or volume_m3 and a "
                      "material), incline_deg, and mu or a surface.")
        return payload, []
    result = {"blocks": rows, "assumptions": list(ENGINEERING_ASSUMPTIONS)}
    if members:
        result["members"], result["member_assumptions"] = members, list(MEMBER_ASSUMPTIONS)
    if tool_wear:
        result["tool_wear"] = tool_wear
    return payload, [{"kind": "engineering", "result": result}]


@_safe
def engineering(obj: dict, issues: list) -> tuple[dict, list]:
    """For the megalithic-engineering-calculator: pulling force, crew, ground pressure and copper wear for each block."""
    return _engineering(obj, issues)


# ---------------------------------------------------------------- 2. geological-weathering-evaluator
DISSOLUTION_KEYS = ("dissolution", "dissolution_mass_balance", "mass_balance", "dissolution_balance", "bogli_franke", "dissolution_kinetics")
DIFFUSION_KEYS = ("diffusion", "diffusion_kinetics", "diffusion_chronology", "subsurface_diffusion")
VP_KEYS = ("vp_profiles", "vp_profile", "seismic_profiles", "p_wave_profiles", "seismic_refraction")
AREA_M2_KEYS = ("area_m2", "area", "surface_area_m2", "wall_area_m2")
DEPTH_M_KEYS = ("depth_m", "depth", "mean_depth_m", "erosion_depth_m", "recession_m")
COVERAGE_KEYS = ("coverage_factor", "coverage", "coverage_fraction")
ROCK_DENSITY_KEYS = ("density_kg_m3", "density", "density_g_cm3")
PURITY_KEYS = ("purity_fraction", "purity", "caco3_fraction", "calcite_fraction")
C_EFF_KEYS = ("c_eff_kg_m3", "c_eff", "effective_concentration_kg_m3")
VOID_KEYS = ("void_volume_m3", "v_void_m3", "v_void", "void_volume")
DISSOLVED_KEYS = ("dissolved_mass_kg", "mass_kg", "m_kg", "dissolved_mass", "dissolved_mass_t")
Q_KEYS = ("q_total_m3", "q_total", "q_m3", "runoff_volume_m3", "runoff_m3", "claimed_q_m3", "q")
CATCHMENT_KEYS = ("catchment_area_m2", "catchment_m2")
DISSOLUTION_INPUT_KEYS = set(AREA_M2_KEYS + DEPTH_M_KEYS + COVERAGE_KEYS + ROCK_DENSITY_KEYS + PURITY_KEYS + C_EFF_KEYS + CATCHMENT_KEYS
                             + ("eta", "kinetic_efficiency", "c_eq_kg_m3", "c_eq"))
Z1_KEYS, Z2_KEYS = ("z1_m", "z1", "depth1_m", "z_1"), ("z2_m", "z2", "depth2_m", "z_2")
D_BOTH_KEYS, D1_KEYS, D2_KEYS = ("d_eff", "d", "d_eff_m2_per_year"), ("d1", "d_1", "d1_eff", "d1_m2_per_year"), ("d2", "d_2", "d2_eff", "d2_m2_per_year")
T1_KEYS = ("t1_years", "t1", "age1_years", "t_1", "t1_yr")
T2_KEYS = ("t2_years", "t2", "age2_years", "claimed_t2_years", "t_2", "t2_yr")
DIFFUSION_INPUT_KEYS = set(Z1_KEYS + Z2_KEYS + D_BOTH_KEYS + D1_KEYS + D2_KEYS + T1_KEYS)
WEATHERING_ASSUMPTIONS = (
    "Bögli-Franke mass balance: V_void = area × depth × coverage_factor; M = V_void × density × purity_fraction; Q_total = M / C_eff.",
    "Parabolic diffusion: (z1 / z2)² = (D1 t1) / (D2 t2), so t2 = t1 × (z2 / z1)² × D1 / D2.",
    "Vp ratios are each profile's velocity over the fastest one; a lower ratio suggests more weathered or fractured rock.",
    f"A claimed figure is flagged when it is more than {TOLERANCE:.0%} outside the app's figure.",
)


def _dissolution(d: dict, where: str, issues: list):
    who = _p(where)
    assumed = []
    _, area = _positive(d, AREA_M2_KEYS, who, issues, "area", "area", "m2")
    _, depth = _positive(d, DEPTH_M_KEYS, who, issues, "depth", "length", "m")
    coverage = _fraction(d, COVERAGE_KEYS, 1.0, who, issues, assumed)
    dk, dv = _pick(d, *ROCK_DENSITY_KEYS)
    r, why, had_unit = _measure(dv, "density", "kg/m3") if dk else (None, None, False)
    density = _mid(r)
    if dk and (density is None or density <= 0):
        why = why or "isn't a usable density"
        issues.append(f"{who}{dk} {_shown(dv)} {why}; the app used {ROCK_KG_M3:,.0f} kg/m³.")
        density = None
    if density is not None and not had_unit and (dk == "density_g_cm3" or density < 20):
        density *= 1000
    if density is None:
        density = ROCK_KG_M3
        assumed.append(f"density_kg_m3 {ROCK_KG_M3:,.0f} (default)")
    purity = _fraction(d, PURITY_KEYS, PURITY, who, issues, assumed)
    ck, cv = _pick(d, *C_EFF_KEYS)
    c_eff, why, _ = _measure(cv, "density", "kg/m3") if ck else (None, None, False)
    if ck and (c_eff is None or c_eff[0] <= 0):
        why = why or "isn't a usable concentration"
        issues.append(f"{who}{ck} {_shown(cv)} {why}; the app used 0.03 to 0.05 kg/m³.")
        c_eff = None
    if c_eff is None:
        eta, c_eq = _num(_pick(d, "eta", "kinetic_efficiency")[1]), _mid(_measure(_pick(d, "c_eq_kg_m3", "c_eq")[1], "density", "kg/m3")[0])
        if eta and c_eq and eta > 0 and c_eq > 0:
            c_eff = (eta * c_eq, eta * c_eq)
            assumed.append("C_eff = eta × C_eq from the skill's values")
    if c_eff is None:
        c_eff = C_EFF_KG_M3
        assumed.append("c_eff_kg_m3 0.03 to 0.05 (the skill's range for rapid runoff)")

    void = area * depth * coverage if area and depth else None
    claimed = {}
    vk, given = _positive(d, VOID_KEYS, who, issues, "void volume", "volume", "m3")
    if void is None and given:
        void = given
        assumed.append(f"void volume taken from {vk}, since area and depth weren't both given")
    elif void is not None and given:
        claimed[vk] = _claim(d, (vk,), (void, void), who, issues, " m³", kind="volume", units=("m3", None))[1]
    _, catchment = _positive(d, CATCHMENT_KEYS, who, issues, "catchment area", "area", "m2")
    inputs = {"area_m2": _sig(area), "depth_m": _sig(depth), "coverage_factor": _sig(coverage), "density_kg_m3": _sig(density),
              "purity_fraction": _sig(purity), "c_eff_kg_m3": _pair(c_eff), "catchment_area_m2": _sig(catchment)}
    clean = {**_extras(d, DISSOLUTION_INPUT_KEYS, (300, 10000)), **{k: v for k, v in inputs.items() if v is not None}}
    if void is None:
        issues.append(f"{where} needs area_m2 and depth_m (or void_volume_m3), so the mass balance couldn't be run.")
        return clean, None
    mass = void * density * purity
    q = (mass / c_eff[1], mass / c_eff[0])
    for keys, rng, unit, kilo, kind, units in ((DISSOLVED_KEYS, (mass, mass), " kg", ("dissolved_mass_t",), "mass", ("kg", "t")),
                                               (Q_KEYS, q, " m³", (), "volume", ("m3", None))):
        k, c = _claim(d, keys, rng, who, issues, unit, kilo, kind, units)
        if c:
            claimed[k] = c
    out = {"inputs": inputs, "void_volume_m3": _sig(void), "dissolved_mass_kg": _sig(mass), "q_total_m3": _pair(q),
           "assumed": assumed, "claimed": {k: v for k, v in claimed.items() if v}}
    if catchment:
        out["runoff_depth_over_catchment_mm"] = [_sig(q[0] / catchment * 1000), _sig(q[1] / catchment * 1000)]
    return clean, out


def _diffusion(d: dict, where: str, issues: list):
    who = _p(where)
    _, z1 = _positive(d, Z1_KEYS, who, issues, "depth", "length", "m")
    _, z2 = _positive(d, Z2_KEYS, who, issues, "depth", "length", "m")
    _, d_both = _positive(d, D_BOTH_KEYS, who, issues, "diffusivity", "diffusivity", "m2/yr")
    _, d1 = _positive(d, D1_KEYS, who, issues, "diffusivity", "diffusivity", "m2/yr")
    _, d2 = _positive(d, D2_KEYS, who, issues, "diffusivity", "diffusivity", "m2/yr")
    _, t1 = _positive(d, T1_KEYS, who, issues, "age", "time", "years")
    assumed = []
    both = d_both if d1 is None and d2 is None else None
    given = {"d1": d1 or both, "d2": d2 or both}
    if d1 is None and d2 is None:
        d1 = d2 = d_both or 1.0
        assumed.append("D1 = D2 (the same effective diffusivity on both surfaces)")
    elif d1 is None or d2 is None:
        d1 = d2 = d1 or d2
        assumed.append("D1 = D2, since only one was given")
    inputs = {"z1_m": _sig(z1), "z2_m": _sig(z2), "d1": _sig(d1), "d2": _sig(d2), "t1_years": _sig(t1)}
    clean = {**_extras(d, DIFFUSION_INPUT_KEYS, (300, 10000)),
             **{k: v for k, v in inputs.items() if v is not None and given.get(k, v) is not None}}  # an assumed D isn't saved as the skill's
    if not z1 or not z2:
        issues.append(f"{where} needs z1_m and z2_m, so the diffusion chronology couldn't be run.")
        return clean, None
    factor = (z2 / z1) ** 2 * d1 / d2
    out = {"inputs": inputs, "depth_ratio_squared": _sig((z2 / z1) ** 2), "t2_over_t1": _sig(factor), "t2_years": None,
           "assumed": assumed, "claimed": {}}
    if t1:
        t2 = t1 * factor
        out["t2_years"] = _sig(t2)
        out["d1_eff_m2_per_year"] = _sig(z1 ** 2 / (4 * t1))
        k, c = _claim(d, T2_KEYS, (t2, t2), who, issues, " years", kind="time", units=("years", None))
        if c:
            out["claimed"][k] = c
    else:
        k, t2 = _positive(d, T2_KEYS, who, issues, "age", "time", "years")
        if t2:
            out["implied_t1_years"] = _sig(t2 / factor)
            assumed.append(f"no t1_years, so the app worked back from {k}")
        else:
            issues.append(f"{where} has no t1_years (a known age for surface 1), so only the ratio of ages was computed.")
    return clean, out


def _vp(raw, where: str, issues: list):
    if isinstance(raw, dict) and not any(k in _keys(raw) for k in ("label", "name", "vp_m_s", "vp", "vp_km_s")):
        raw = [{"label": k, "vp_m_s": v} for k, v in list(raw.items())[:MAX_LIST + 1]]
    rows, clean = [], []
    for i, p in enumerate(_list(raw, where, issues)):
        p = _keys(p) if isinstance(p, dict) else {"vp_m_s": p}
        label = _text(_pick(p, "label", "name", "location", "face", "line", "id")[1], 200) or f"Profile {i + 1}"
        k, v = _pick(p, "vp_m_s", "vp", "velocity_m_s", "velocity", "vp_km_s")
        r, _, had_unit = _measure(v, "velocity", "m/s") if k else (None, None, False)
        x = _mid(r)
        if x is None or x <= 0:
            issues.append(f"{where} '{label}' has no usable P-wave velocity; skipped.")
            continue
        note = None
        if not had_unit and (k == "vp_km_s" or x < 20):
            x *= 1000
            note = "read as km/s"
        rows.append({"label": label, "vp_m_s": _sig(x), "note": note})
        clean.append({**_extras(p, {"label", "name", "location", "face", "line", "id", k}, (50, 2000)), "label": label, "vp_m_s": _sig(x)})
    if not rows:
        return clean, None
    fastest = max(r["vp_m_s"] for r in rows)
    for r in rows:
        r["ratio_to_fastest"] = _sig(r["vp_m_s"] / fastest, 3)
    return clean, rows


def _weathering(obj, issues: list, where: str = "") -> tuple[dict, list]:
    d = _flatten(_keys(obj), "geological_baseline")
    dk, dis = _pick(d, *DISSOLUTION_KEYS)
    if dk is None and any(not _empty(d.get(k)) for k in AREA_M2_KEYS[:1] + VOID_KEYS[:1]):
        dk, dis = "dissolution", d
    fk, dif = _pick(d, *DIFFUSION_KEYS)
    if fk is None and not _empty(d.get("z1_m")) and not _empty(d.get("z2_m")):
        fk, dif = "diffusion", d
    vk, vps = _pick(d, *VP_KEYS)
    payload = _extras(d, set(DISSOLUTION_KEYS + DIFFUSION_KEYS + VP_KEYS) | {"geological_baseline"}
                      | (DISSOLUTION_INPUT_KEYS if dis is d else set()) | (DIFFUSION_INPUT_KEYS if dif is d else set()))
    result = {"dissolution": None, "diffusion": None, "vp_profiles": None, "assumptions": list(WEATHERING_ASSUMPTIONS)}
    for key, raw, fn, slot in ((dk, dis, _dissolution, "dissolution"), (fk, dif, _diffusion, "diffusion")):
        if key is None:
            continue
        field = _p(where, key)[:-1]
        if not isinstance(raw, dict):
            issues.append(f"{field} should be an object; it was ignored.")
            continue
        payload[slot], result[slot] = fn(_keys(raw), field, issues)
    if vk is not None:
        payload["vp_profiles"], result["vp_profiles"] = _vp(vps, _p(where, vk)[:-1], issues)
    if not any(result[k] for k in ("dissolution", "diffusion", "vp_profiles")):
        if dk is None and fk is None and vk is None:
            issues.append(f"{where or 'The analysis'} has no dissolution, diffusion or vp_profiles section, so the app had nothing to recompute.")
        return payload, []
    return payload, [{"kind": "weathering", "result": result}]


@_safe
def weathering(obj: dict, issues: list) -> tuple[dict, list]:
    """For the geological-weathering-evaluator: dissolution mass balance, diffusion chronology and relative Vp."""
    return _weathering(obj, issues)


# ---------------------------------------------------------------- 3. anomalous-archaeometry-analyzer
RUNOUT_KEYS = ("runout_mm", "runout", "tir_mm", "total_indicated_runout_mm")
RUNOUT_UM_KEYS = ("runout_um", "runout_microns", "runout_micron")
PRECISION_KEYS = {"concentricity": ("concentricity_mm", "concentricity"),
                  "wall_thickness_variance_mm": ("wall_thickness_variance_mm", "wall_thickness_variance", "wall_variance_mm",
                                                 "wall_thickness_deviation_mm"),
                  "flatness_mm": ("flatness_mm", "flatness"), "tolerance_mm": ("tolerance_mm", "tolerance")}
PRECISION_ALL = tuple(k for ks in PRECISION_KEYS.values() for k in ks)
INSTRUMENT_KEYS = ("instrument", "instrument_used", "measured_with", "measurement_method", "device", "equipment", "scanner", "method")
CALIBRATION_KEYS = ("calibrated", "calibration", "calibration_statement", "certified", "traceable")
PITCH_KEYS = ("striation_pitch_mm_per_rev", "feed_rate_mm_per_rev", "feed_mm_per_rev", "spiral_pitch_mm_per_rev")
METROLOGY_FIELD_KEYS = set(RUNOUT_KEYS + RUNOUT_UM_KEYS + PRECISION_ALL + INSTRUMENT_KEYS + CALIBRATION_KEYS + PITCH_KEYS)
METROLOGY_KEYS = ("metrology", "measurements", "metrology_data")
PROCESS_KEYS = ("composition", "materials", "processes", "metallurgy")
HYPOTHESIS_KEYS = ("hypotheses", "hypothesis_matrix", "hypothesis_evaluation", "hypothesis_evaluation_matrix", "hypothesis_scores",
                   "evaluation_matrix")
HYPOTHESES = {"A": "mainstream craftsmanship", "B": "lost or advanced technology", "C": "modern contamination, forgery or misattribution"}
TEMP_KINDS = {"melting_point_c": "melting", "smelting_temp_c": "smelting", "working_temp_c": "working"}
TEMP_KEYS = ("required_temp_c", "required_temperature_c", "temperature_c", "temp_c", "melting_point_c", "working_temp_c",
             "process_temp_c", "smelting_temp_c", "temperature")
METHOD_KEYS = ("method", "required_method", "requires", "technique", "furnace", "process")
NAME_KEYS = ("material", "name", "alloy", "metal", "process", "id")


def _calibrated(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = _text(v) or ""
    return bool(s) and not NOT_CALIBRATED_RE.search(s.replace("’", "'"))


def _metrology(m: dict, where: str, issues: list):
    who = _p(where)
    out = {"runout_mm": None, "freehand_threshold_mm": FREEHAND_RUNOUT_MM, "beyond_freehand_threshold": None, "flags": []}
    claims = []
    k, v = _pick(m, *RUNOUT_KEYS)
    scale, unit = 1.0, "mm"
    if k is None:
        k, v = _pick(m, *RUNOUT_UM_KEYS)
        scale, unit = 1000.0, "um"
    if k is not None:
        r, why, _ = _measure(v, "length", unit)
        runout = None if r is None else _mid(r) / scale
        if runout is None or runout < 0:
            why = why or "isn't a usable runout"
            issues.append(f"{who}{k} {_shown(v)} {why}.")
        else:
            claims.append(k)
            out["runout_mm"] = _sig(runout)
            out["beyond_freehand_threshold"] = runout < FREEHAND_RUNOUT_MM
            if runout < FREEHAND_RUNOUT_MM:
                out["flags"].append(f"Runout {_fmt(runout)} mm is under {FREEHAND_RUNOUT_MM} mm, beyond the freehand threshold the skill "
                                    "names. That is a screening flag, not a finding: compare the piece with controls measured the same way "
                                    "(modern lathe work, modern handwork, excavated pieces). It says nothing about when the piece was made.")
    for name, keys in PRECISION_KEYS.items():
        pk, pv = _pick(m, *keys)
        if pk is not None:
            claims.append(pk)
            r, why, _ = _measure(pv, "length", "mm")
            x = _mid(r)
            if why:
                issues.append(f"{who}{pk} {_shown(pv)} {why}.")
            out[name] = _sig(x) if x is not None else _text(pv, 200)
    ik, iv = _pick(m, *INSTRUMENT_KEYS)
    instrument = _text(iv, 300) if ik else None
    calibrated = _calibrated(_pick(m, *CALIBRATION_KEYS)[1])
    consumer = bool(instrument and CONSUMER_RE.search(instrument))
    out.update(instrument=instrument, calibrated=calibrated, consumer_instrument=consumer)
    if claims and not instrument:
        issues.append(f"{who}{', '.join(claims)} is given with no instrument, so the precision claim can't be weighed; the skill asks "
                      "whether it came from certified metrology or an uncalibrated consumer scan.")
    elif claims and consumer and not calibrated:
        issues.append(f"{who}instrument '{instrument[:120]}' is a consumer, phone, app or photogrammetry scan with no calibration "
                      f"statement, so {', '.join(claims)} can't be taken as certified metrology.")
    pk, pv = _pick(m, *PITCH_KEYS)
    r, why, _ = _measure(pv, "pitch", "mm") if pk else (None, None, False)
    pitch = _mid(r)
    if why:
        issues.append(f"{who}{pk} {_shown(pv)} {why}.")
    if pitch is not None:
        out["striation_pitch_mm_per_rev"] = _sig(pitch)
        if pitch > POWER_FEED_MM_PER_REV:
            out["flags"].append(f"Grooves {_fmt(pitch)} mm a turn apart are over the {POWER_FEED_MM_PER_REV:.0f} mm mark for a possible power feed. That is a screening flag, not a finding: "
                                "trace the groove at several heights and note its breaks. Christopher Dunn measured 1.27 to 2.03 mm on Petrie's Core 7 and argued from its unevenness against a precise mechanical feed.")
    clean = {**_extras(m, METROLOGY_FIELD_KEYS, (300, 10000)),
             **{k2: out[k2] for k2 in ("runout_mm", *PRECISION_KEYS, "instrument", "calibrated", "striation_pitch_mm_per_rev")
                if out.get(k2) is not None}}
    return clean, out


def _process_entries(raw) -> list:
    if isinstance(raw, dict):
        d = _keys(raw)
        if _pick(d, *NAME_KEYS)[0]:
            return [d]
        lk, lv = _pick(d, "processes", "materials", "items", "entries")
        if isinstance(lv, list):
            return lv
        return [{"material": k, **(_keys(v) if isinstance(v, dict) else {"detail": v})} for k, v in list(raw.items())[:MAX_LIST + 1]]
    if isinstance(raw, str):
        return [{"material": raw}]
    return raw if isinstance(raw, list) else []


def _process(raw, i: int, where: str, issues: list):
    e = _keys(raw) if isinstance(raw, dict) else {"material": raw}
    nk, nv = _pick(e, *NAME_KEYS)
    name = _text(nv, 200) or f"Entry {i + 1}"
    tk, tv = _pick(e, *TEMP_KEYS)
    r, why, _ = _measure(tv, "temperature", "c") if tk else (None, None, False)
    temp = _mid(r)
    mk, mv = _pick(e, *(k for k in METHOD_KEYS if k != nk))
    method = _text(mv, 300) if mk else None
    hay = f"{name} {method or ''}".lower()
    if why:
        issues.append(f"{where} entry '{name}' {tk} {_shown(tv)} {why}.")
    kind = TEMP_KINDS.get(tk)
    match = next((row for row in PROCESS_TABLE if re.search(row[1], hay)), None)
    cap, note = None, None
    if match:
        cap = "modern" if match[3] == MODERN else ("blast furnace" if match[3] else "documented")
        note = f"needs {match[3]}" if match[3] else match[5]
        if match[0] == "platinum" and ((MELTED_RE.search(hay) and not SINTERED_RE.search(hay)) or (temp is not None and kind != "melting" and temp > PLATINUM_MAX_C + TEMP_MARGIN_C)):
            cap, note = "modern", "melting platinum takes about 1,768 °C, a modern process"
        if temp is not None and match[2] and kind in (None, match[4]) and not (match[2][0] - TEMP_MARGIN_C <= temp <= match[2][1] + TEMP_MARGIN_C):
            issues.append(f"{where} entry '{name}' {tk} {_fmt(temp)} °C doesn't match the skill's table for {match[0]} "
                          f"({_fmt_range(match[2], ' °C')}).")
    elif temp is not None:
        cap = "modern" if temp > ANCIENT_MAX_C else "documented"
        if temp > ANCIENT_MAX_C:
            note = f"{_fmt(temp)} °C is above the {ANCIENT_MAX_C:,.0f} °C top of the skill's ancient furnace table"
    if MODERN_METHOD_RE.search(hay) and cap != "modern":
        cap, note = "modern", "names a modern process (electrolysis, vacuum, induction, plasma or arc)"
    elif "blast furnace" in hay and cap in (None, "documented"):
        cap, note = "blast furnace", "needs blast furnace conditions"
    row = {"name": name, "matched": match[0] if match else None, "table_c": list(match[2]) if match and match[2] else None,
           "stated_c": _sig(temp), "method": method, "capability": cap,
           "exceeds_documented_ancient_capability": None if cap is None else cap == "modern", "note": note}
    clean = {**_extras(e, set(NAME_KEYS) | set(TEMP_KEYS) | set(METHOD_KEYS), (100, 4000)),
             **{k: v for k, v in {"name": name, "required_temp_c": _sig(temp), "method": method}.items() if v is not None}}
    return clean, row


_OUT_OF = re.compile(rf"({_NUM})\s*(?:/|out of)\s*({_NUM})")


def _score_value(v):
    """(value, explicit): '7/10', '7 out of 10' and '70%' say what they are out of; 7 or 70 doesn't."""
    if isinstance(v, str):
        m = _OUT_OF.search(_number_text(v))
        if m and (_finite(m.group(2)) or 0) > 0:
            return _finite(m.group(1)) / _finite(m.group(2)), True
    return _num(v), isinstance(v, str) and "%" in v


def _score_scale(values, field: str, issues: list):
    """What a set of scores is out of: 1, 100 when they are plainly percentages, or None when that can't be told. An issue says which."""
    bare = [x for x, explicit in map(_score_value, values) if x and x > 0 and not explicit]
    top = max(bare, default=0)
    if top <= 1 or (top <= 10 and (top < 2 or min(bare) < 1)):
        return 1
    if 10 < top <= 100 and min(bare) >= 1:
        issues.append(f"{field} scores above 1 were read as percentages.")
        return 100
    issues.append(f"{field} scores ({', '.join(_fmt(x) for x in bare)}) don't say what they are out of, so they were left out (give each from 0 to 1).")
    return None


def _on_scale(v, scale):
    """(score, readable): the score on a 0 to 1 scale; (None, True) for one left out because its scale can't be told."""
    x, explicit = _score_value(v)
    if x is None:
        return None, False
    if explicit or 0 < x < 1:
        return x, True
    return (None if scale is None else x / scale), True


def _hyp_letter(key: str, name: str):
    m = re.match(r"^(?:hyp(?:othesis)?[\s_\-.:]*)?([abc])(?:\b|_|$)", (key or "").strip().lower())
    if m:
        return m.group(1).upper()
    s = f"{key} {name}".lower()
    if re.search(r"contaminat|forg|misattribut|hoax|fake", s):
        return "C"
    if re.search(r"lost|advanced|alternative|machine", s):
        return "B"
    if re.search(r"mainstream|craft|orthodox|genuine", s):
        return "A"
    return None


def _hypotheses(raw, field: str, issues: list, required: bool):
    if _empty(raw):
        if required:
            issues.append("The analysis has no hypothesis matrix; the skill asks for hypotheses A (mainstream craftsmanship), "
                          "B (lost or advanced technology) and C (modern contamination, forgery or misattribution).")
        return None
    items = []  # (key, name, raw score)
    entries = list(raw.items()) if isinstance(raw, dict) else list(enumerate(raw)) if isinstance(raw, list) else [(0, raw)]
    for key, v in entries[:MAX_LIST]:
        if isinstance(v, dict):
            vk = _keys(v)
            if isinstance(key, int):
                key = _pick(vk, "id", "key", "letter", "label", "name", "hypothesis")[1] or f"#{key + 1}"
            name = _text(_pick(vk, "name", "label", "hypothesis", "title", "description")[1], 300) or ""
            score = _pick(vk, "score", "feasibility", "feasibility_score", "probability", "likelihood", "weight")[1]
        elif isinstance(v, str) and _num(v) is None:
            key, name, score = (v if isinstance(key, int) else key), v, None
        else:
            name, score = "", v
        items.append((str(key), name, score))
    out = {}
    for key, name, score in items:
        letter = _hyp_letter(key, name)
        if letter and letter not in out:
            out[letter] = {"label": (name or HYPOTHESES[letter])[:300], "score": None, "_raw": score}
    for letter, desc in HYPOTHESES.items():
        if letter not in out:
            issues.append(f"{field} has no hypothesis {letter} ({desc}).")
    scored = any(not _empty(h["_raw"]) for h in out.values())
    scale = _score_scale([h["_raw"] for h in out.values()], field, issues)
    for letter, h in out.items():
        raw_score = h.pop("_raw")
        if _empty(raw_score):
            if scored:
                issues.append(f"{field}.{letter} has no score although the other hypotheses are scored.")
            continue
        x, readable = _on_scale(raw_score, scale)
        if readable and x is None:
            continue
        if x is None:
            issues.append(f"{field}.{letter} score {_shown(raw_score)} isn't a number from 0 to 1.")
        elif not 0 <= x <= 1:
            issues.append(f"{field}.{letter} score {_fmt(x)} is outside 0 to 1; clamped.")
            h["score"] = float(max(0, min(1, x)))
        else:
            h["score"] = _sig(x, 4)
    return {letter: {"present": letter in out, **out.get(letter, {"label": HYPOTHESES[letter], "score": None})} for letter in HYPOTHESES}


def _archaeometry(obj, issues: list, where: str = "", require_matrix: bool = True) -> tuple[dict, list]:
    d = _flatten(_keys(obj), "metrology_and_tooling")
    mk, met = _pick(d, *METROLOGY_KEYS)
    met = _flatten(_keys(met), "metrology") if isinstance(met, dict) else None
    loose = met is None and any(not _empty(d.get(k)) for k in RUNOUT_KEYS + RUNOUT_UM_KEYS + PITCH_KEYS + PRECISION_ALL)
    if loose:  # metrology fields sit directly in the section (as in a dossier's metrology_and_tooling)
        mk, met = None, {k: v for k, v in d.items() if k in METROLOGY_FIELD_KEYS}
    pk, procs = _pick(d, *PROCESS_KEYS)
    hk, hyp = _pick(d, *HYPOTHESIS_KEYS)
    skip = set(METROLOGY_KEYS + PROCESS_KEYS + HYPOTHESIS_KEYS + TOOL_WEAR_KEYS) | {"metrology_and_tooling"}
    payload = _extras(d, skip | (METROLOGY_FIELD_KEYS if loose else set()))
    result = {"metrology": None, "processes": [], "exceeds_documented_capability": [], "needs_blast_furnace": [], "hypotheses": None,
              "flags": []}
    if met is not None:
        payload["metrology"], result["metrology"] = _metrology(met, _p(where, mk)[:-1], issues)
    if pk is not None:
        field = _p(where, pk)[:-1]
        for i, e in enumerate(_list(_process_entries(procs), field, issues)):
            clean, row = _process(e, i, field, issues)
            payload.setdefault(pk, []).append(clean)
            result["processes"].append(row)
            if row["capability"] == "modern":
                result["exceeds_documented_capability"].append(row["name"])
                result["flags"].append(f"'{row['name']}' needs more than the documented ancient processes in the skill's table.")
            elif row["capability"] == "blast furnace":
                result["needs_blast_furnace"].append(row["name"])
    result["hypotheses"] = _hypotheses(hyp, _p(where, hk)[:-1], issues, require_matrix)
    if result["hypotheses"]:
        payload["hypotheses"] = {k: {"label": v["label"], "score": v["score"]} for k, v in result["hypotheses"].items() if v["present"]}
    tk, tw = _pick(d, *TOOL_WEAR_KEYS)
    tool_wear = _copper(_keys(tw) if isinstance(tw, dict) else d, _p(where, tk), issues)
    if tool_wear:
        result["tool_wear"] = tool_wear
        if isinstance(tw, dict):
            payload[tk] = _bounded(tw, [200, 8000])
    prov = _text(_pick(d, "provenance", "find_context")[1], 500)
    if prov and UNPROVENANCED_RE.search(prov):
        result["flags"].append("The provenance isn't a secure in-situ excavation; the skill asks to keep such artifacts apart from "
                               "excavated ones.")
    if not (result["metrology"] or result["processes"] or result["hypotheses"] or tool_wear):
        issues.append(f"{where or 'The analysis'} has no metrology, composition, hypothesis matrix or tool-wear figures the app could check.")
        return payload, []
    return payload, [{"kind": "archaeometry", "result": result}]


@_safe
def archaeometry(obj: dict, issues: list) -> tuple[dict, list]:
    """For the anomalous-archaeometry-analyzer: runout against the freehand threshold, instrument trust, processes against the
    melting and working table, and the A/B/C hypothesis matrix."""
    return _archaeometry(obj, issues)


# ---------------------------------------------------------------- 4. universal-symbol-tracer
OCC_KEYS = ("global_occurrences", "occurrences", "instances", "global_instances", "sites")
CATALOG_KEYS = ("symbols", "glyphs", "catalog", "catalogue", "motifs")
SYMBOL_ID_KEYS = ("symbol_id", "symbol", "id", "name", "motif")
SITE_KEYS = ("site", "site_name", "location", "place", "name")
COUNTRY_KEYS = ("country", "nation", "region")
SUBSTRATE_KEYS = ("substrate", "material", "medium")
CONTEXT_KEYS = ("context", "setting")
QID_KEYS = ("qid", "wikidata", "wikidata_id", "wikidata_qid")
DATE_KEYS = ("date", "dating", "date_range", "dated", "dates", "period", "age", "chronology", "dating_strata", "strata", "year")
OCC_FIELD_KEYS = set(SITE_KEYS + COUNTRY_KEYS + SUBSTRATE_KEYS + CONTEXT_KEYS + QID_KEYS + DATE_KEYS)
DATUM_KEYS = ("earliest_known_datum", "earliest_datum", "earliest_known", "earliest_occurrence")
DUAL_KEYS = ("dual_paradigm_analysis", "dual_paradigm", "paradigms", "comparative_analysis")
ORTHODOX_KEYS = ("orthodox", "orthodox_model", "orthodox_assessment", "orthodox_academic_model", "mainstream", "mainstream_model")
ALTERNATIVE_KEYS = ("alternative", "alternative_model", "alternative_assessment", "alternative_esoteric_deep_antiquity_model",
                    "deep_antiquity", "deep_antiquity_model", "esoteric")
ANOMALY_KEYS = ("open_anomalies", "anomalies", "unresolved_anomalies")
ERA = r"(?:BCE|BC|CE|AD|BP)"
_AFTER_ERA = r"(?![A-Za-z])"
_DATE = rf"(?:({ERA})\s*)?(-?\d[\d,]*(?:\.\d+)?)(?:\s*({ERA}){_AFTER_ERA})?"
_TO = r"\s*(?:-|–|—|/|\bto\b|\buntil\b|\btill\b|\bthrough\b)\s*"
_DATE_RANGE = rf"{_DATE}{_TO}(?:{_DATE}|((?:the\s+)?present(?:\s+day)?|today|now)\b)"
_ONE_DATE_RE, _DATE_RANGE_RE = re.compile(rf"^{_DATE}$", re.I), re.compile(rf"^{_DATE_RANGE}$", re.I)
_IN_TEXT_ONE, _IN_TEXT_RANGE = re.compile(rf"(?<![\d.,]){_DATE}", re.I), re.compile(rf"(?<![\d.,]){_DATE_RANGE}", re.I)
_LABEL_RE = re.compile(r"\b(?:phase|layer|level|strat(?:um|a)|stage|period|building|temple|type|group|area|trench|unit|enclosure|house|room|tomb|grave|"
                       r"no|number|fig|figure)\.?\s*$", re.I)
_PERIOD_RE = re.compile(rf"(\d+)(?:st|nd|rd|th)?(?:{_TO}(\d+))?(?:st|nd|rd|th)[\s-]+(centur(?:y|ies)|cent\.?|c\.?|millenni(?:um|a)|mill\.?)"
                        rf"(?![a-z])\s*(?:({ERA}){_AFTER_ERA})?", re.I)
MAX_YEARS = 1e7
UNREADABLE, UNCLEAR, LATER = "isn't a date the app could read", "could be BC or AD", "is after today"
DOTTED = "has a dot that could mark thousands or a decimal"
_DOTTED_RE = re.compile(r"-?\d{1,3}\.\d{3}")


def _clean_date(s: str) -> str:
    s = re.sub(r"[\u00a0\u2009\u202f]", " ", s).replace("−", "-")
    s = re.sub(r"\bB\.\s*C\.\s*E\.?(?![a-z])", "BCE", s, flags=re.I)
    s = re.sub(r"\bB\.\s*C\.?(?![a-z])", "BC", s, flags=re.I)
    s = re.sub(r"\bA\.\s*D\.?(?![a-z])", "AD", s, flags=re.I)
    s = re.sub(r"\bC\.\s*E\.?(?![a-z])", "CE", s, flags=re.I)
    s = re.sub(r"(?:\bcal\.?\s*)?(?:(?:years?|yrs?)\.?\s*)?(?:\bcal\.?\s*)?(?:B\.\s?P\.?|\bBP|(?<=\d)BP|before (?:the )?present)(?![a-z])", " BP", s, flags=re.I)
    s = re.sub(r"(?:years?|yrs?)\.?\s+(?:ago|old)\b|(?<=[\d\s])ya\b", " BP", s, flags=re.I)
    s = re.sub(r"\bcal\.?\s*(?=[BAC\d])", "", s, flags=re.I)
    s = re.sub(r"(?:±|\+/-)\s*[\d,]+", " ", s)
    s = re.sub(r"(?<!\dst )(?<!\dnd )(?<!\drd )(?<!\dth )\b(?:c|ca|circa|approx|approximately|about|around)\.?\s*(?=\d|(?:AD|BC|CE)\b)", "", s, flags=re.I)
    s = re.sub(r"\bbetween\s+(.+?)\s+and\s+", r"\1 - ", s, flags=re.I)
    s = re.sub(rf"(?<![\d.,])(\d{{1,3}}) (\d{{3}})(?=\s*(?:{ERA}\b|-|–|—|to\b))", r"\1\2", s, flags=re.I) if re.match(r"\W*\d", s) else s
    # Thousands and millions: '12 ka', '12-10 kya', '2.6 Ma', '9.6k BC'.
    n, tail = r"(\d[\d,]*(?:\.\d+)?)", rf"(?:\s*(?:({ERA}){_AFTER_ERA}|ago\b))?"
    for unit, size in ((r"(?:ka|kya|kyrs?|k(?=\s*(?:BC|BP|CE|AD)))", 1e3), (r"(?:ma|mya|myrs?|million)", 1e6)):
        big = lambda m, i, size=size: f"{float(m.group(i).replace(',', '')) * size:.0f}"  # noqa: E731
        s = re.sub(rf"{n}\s*(?:-|–|—|to)\s*{n}\s*{unit}{_AFTER_ERA}{tail}", lambda m: f"{big(m, 1)} - {big(m, 2)} {m.group(3) or 'BP'}", s, flags=re.I)
        s = re.sub(rf"{n}\s*{unit}{_AFTER_ERA}{tail}", lambda m: f"{big(m, 1)} {m.group(2) or 'BP'}", s, flags=re.I)
    return re.sub(r"\s+", " ", s.replace("~", "").replace("≈", "")).strip()


def _year_in(n: float, era: str | None):
    """An astronomical year (1 BC = 0) from a number and its era; a number with no era is astronomical already."""
    era = (era or "").upper()
    if era.startswith("BC") and not n:
        return None  # there is no year 0 BC
    y = 1950 - n if era == "BP" else 1 - abs(n) if era.startswith("BC") else n
    return float(y) if math.isfinite(y) and abs(y) <= MAX_YEARS else None


def _span(a, b):
    """(years, problem) for one or two years: a year after today is kept, and said so."""
    if a is None or b is None:
        return None, UNREADABLE
    return (min(a, b), max(a, b)), (LATER if max(a, b) > datetime.now().year else None)


def _single(n: float, era: str | None):
    if era is None and n > datetime.now().year:
        return None, UNCLEAR
    y = _year_in(n, era)
    return _span(y, y)


def _shorthand(n1: float, n2: float) -> bool:
    """Whether the first figure leaves its thousands to the second, as in '45-40,000 BP' and '20-25,000 years ago'."""
    return n2 >= 1000 and n2 % 1000 == 0 and n2 / 5 <= n1 * 1000 <= n2 * 5


def _between(n1: float, e1, n2: float, e2):
    """Two figures and their eras, one of which may cover both. Without any era, only an ascending pair of past years is plainly AD."""
    if not e1 and not e2:
        if (n1 >= 0 and n2 >= 0 and n1 > n2) or max(n1, n2) > datetime.now().year:
            return None, UNCLEAR
    elif not e2:
        if e1.upper().startswith("BC") and n2 > n1:
            return None, UNCLEAR  # '200 BC - 300' may run into AD
        e2 = e1
    elif not e1 and n1 >= 0:
        e1 = e2
        if e2.upper() not in ("AD", "CE") and _shorthand(n1, n2):
            n1 *= 1000
    return _span(_year_in(n1, e1), _year_in(n2, e2))


def _figure(text: str) -> float:
    return float(text.replace(",", ""))


def _read_match(m, era: str | None):
    """The years in a match of _DATE (3 groups) or _DATE_RANGE (7), with the era to assume when none is written."""
    if any(_DOTTED_RE.fullmatch(g) for g in m.groups() if g):
        return None, DOTTED
    e1, n1, e1b, *rest = m.groups()
    e1, n1 = e1b or e1, _figure(n1)
    if not rest:
        return _single(n1, e1 or (era if n1 >= 0 else None))
    e2, n2, e2b, present = rest
    if present:
        first, why = _single(n1, e1 or (era if n1 >= 0 else None))
        return (None, why) if first is None else _span(first[0], float(datetime.now().year))
    e2, n2 = e2b or e2, _figure(n2)
    if not e1 and not e2 and n1 >= 0 and n2 >= 0:
        e2 = era  # it covers both
    return _between(n1, e1, n2, e2)


def _dates_in(s: str, era: str | None = None):
    """(years, problem) for the figures in a cleaned string: the whole of it first, then the first range or date in it with an era."""
    m = _DATE_RANGE_RE.match(s) or _ONE_DATE_RE.match(s)
    if m:
        return _read_match(m, era)
    dotted = any(_DOTTED_RE.fullmatch(g) for found in _IN_TEXT_ONE.finditer(s) if found.group(1) or found.group(3) for g in found.groups() if g)
    if dotted:
        return None, DOTTED
    for m in _IN_TEXT_RANGE.finditer(s):
        e1, n1, e1b, e2, n2, e2b, present = m.groups()
        if not (e1 or e1b or e2 or e2b):
            continue
        n1 = _figure(n1)
        if not (e1 or e1b or present) and (_LABEL_RE.search(s[:m.start()]) or (n1 < 100 and n1 < _figure(n2) / 1000 and not _shorthand(n1, _figure(n2)))):
            return _single(_figure(n2), e2b or e2)  # 'Phase 2 - 3200 BC'
        return _read_match(m, None)
    for m in _IN_TEXT_ONE.finditer(s):
        if m.group(1) or m.group(3):
            return _read_match(m, None)
    return None, UNREADABLE


def _period_in(s: str):
    """'3rd millennium BC' or '5th-4th c. BC' as its first and last year."""
    found = list(_PERIOD_RE.finditer(s))[:2]
    if not found:
        return None, UNREADABLE
    if len(found) == 2 and not re.fullmatch(_TO, s[found[0].end():found[1].start()], re.I):
        found = found[:1]
    era, years = found[-1].group(4), []
    if not era:
        return None, UNCLEAR
    for m in found:
        size = 1000 if m.group(3).lower().startswith("mill") else 100
        for n in (int(m.group(1)), int(m.group(2) or m.group(1))):
            own = m.group(4) or era
            years += [_year_in((n - 1) * size + 1, own), _year_in(n * size, own)]
    return (None, UNREADABLE) if None in years else _span(min(years), max(years))


def read_date(v, era: str | None = None):
    """(years, problem). years is (earliest, latest) in astronomical years, or None; problem finishes the sentence "'<date>' ...", or is None.
    Reads '9600 BC', 'c. 3200 B.C.', '9600-8200 BC', '200 BC - AD 300', 'AD 600', '12,000 BP', '12 ka', '3rd millennium BC', a number or
    {from, to}. A number without an era is a year as it stands; when it could be BC or AD (6000-4000) it isn't guessed.
    era is what a figure without one means, such as BP for an age."""
    if v is None or isinstance(v, bool):
        return None, UNREADABLE
    if isinstance(v, (int, float)):
        return _single(float(v), era if v >= 0 else None) if _finite(v) is not None else (None, UNREADABLE)
    if isinstance(v, dict):
        d = _keys(v)
        first, last = _pick(d, "from", "start", "earliest", "min", "begin")[1], _pick(d, "to", "end", "latest", "max")[1]
        if first is None and last is None:
            return read_date(_pick(d, "date", "year", "value", "dating")[1], era)
        if all(isinstance(x, (str, int, float)) and not isinstance(x, bool) for x in (first, last)):
            m = _DATE_RANGE_RE.match(_clean_date(f"{str(first)[:120]} - {str(last)[:120]}"))
            if m:
                return _read_match(m, era)
        got = [read_date(x, era) for x in (first, last) if x is not None]
        for unclear in (UNCLEAR, DOTTED):
            if any(why == unclear for _, why in got):
                return None, unclear
        years = [y for span, _ in got if span for y in span]
        return _span(min(years), max(years)) if years else (None, UNREADABLE)
    if not isinstance(v, str):
        return None, UNREADABLE
    s = _clean_date(v[:300])
    outer, inner = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", s)).strip(), " ".join(re.findall(r"\(([^)]*)\)", s))
    span, why = _dates_in(outer, era)
    if span is None and re.search(rf"(?<![A-Za-z]){ERA}{_AFTER_ERA}", inner, re.I):
        in_brackets = _dates_in(_clean_date(inner))
        if in_brackets[0] or in_brackets[1] == DOTTED:
            return in_brackets
    return _period_in(s) if span is None and why == UNREADABLE else (span, why)


def _parse_date(v):
    return read_date(v)[0]


def _date_text(v) -> str:
    """A date as the skill gave it, for an issue sentence."""
    if isinstance(v, dict):
        d = _keys(v)
        ends = [_text(_pick(d, *keys)[1], 40) for keys in (("from", "start", "earliest"), ("to", "end", "latest"))]
        if any(ends):
            return repr(" to ".join(x for x in ends if x))
    return _shown(v)


def year_label(y) -> str | None:
    """-9599 -> '9600 BC', 600 -> 'AD 600' (astronomical years, 1 BC = 0)."""
    if y is None:
        return None
    n = round(1 - y) if y <= 0 else round(y)
    s = f"{n:,}" if n >= 10000 else str(n)
    return f"{s} BC" if y <= 0 else f"AD {s}"


def _qid(v):
    m = re.search(r"\bQ\d{1,12}\b", str(v or ""))
    return m.group(0) if m else None


def _link(find_site, name, qid, state: dict, issues: list):
    if not callable(find_site) or state.get("failed") or not (name or qid):
        return None
    try:
        hit = find_site(name, qid)
    except Exception as exc:  # noqa: BLE001 - the app's lookup must not break filing
        state["failed"] = True
        issues.append(f"The site lookup failed at '{(name or qid)[:80]}' ({type(exc).__name__}), so later occurrences weren't linked to sites.")
        return None
    if not isinstance(hit, dict) or _empty(hit.get("site_id")):
        return None
    return {"site_id": str(hit["site_id"])[:120], "name": _text(hit.get("name"), 200), "lat": _sig(_finite(hit.get("lat"))),
            "lon": _sig(_finite(hit.get("lon")))}


def _occurrence(raw):
    o = _keys(raw) if isinstance(raw, dict) else {"site": raw}
    dk, dv = _pick(o, *DATE_KEYS)
    years, why = read_date(dv, "BP" if dk == "age" else None) if dk else (None, UNREADABLE)
    if years is None and isinstance(raw, str):
        years, why = read_date(raw)
    clean = {"site": _text(_pick(o, *SITE_KEYS)[1], 200), "country": _text(_pick(o, *COUNTRY_KEYS)[1], 120),
             "date": _text(dv, 200) if not isinstance(dv, (dict, list)) else _bounded(dv, [10, 400]),
             "substrate": _text(_pick(o, *SUBSTRATE_KEYS)[1], 300), "context": _text(_pick(o, *CONTEXT_KEYS)[1]),
             "qid": _qid(_pick(o, *QID_KEYS)[1])}
    clean = {**_extras(o, OCC_FIELD_KEYS, (50, 3000)), **{k: v for k, v in clean.items() if v is not None}}
    return clean, years, why, _date_text(dv if dk else raw if isinstance(raw, str) else None)


def _one_symbol(obj, issues: list, find_site, where: str, standalone: bool):
    d = _keys(obj)
    who = _p(where)
    symbol_id = _text(_pick(d, *SYMBOL_ID_KEYS)[1], 200)
    ok, occ_raw = _pick(d, *OCC_KEYS)
    occs = _list(occ_raw, f"{who}{ok or 'global_occurrences'}", issues)
    state, rows, clean_occs, odd = {}, [], [], {UNCLEAR: [], DOTTED: [], LATER: []}
    for i, raw in enumerate(occs):
        clean, years, why, given = _occurrence(raw)
        row = {"site": clean.get("site") or f"Occurrence {i + 1}", "country": clean.get("country"), "date": clean.get("date"),
               "year": _sig(years[0]) if years else None, "year_to": _sig(years[1]) if years and years[1] != years[0] else None,
               "year_label": year_label(years[0]) if years else None}
        for k in ("substrate", "context"):  # shown beside each place in the app's table
            if clean.get(k):
                row[k] = clean[k]
        if find_site is not None:
            row["site_link"] = _link(find_site, clean.get("site"), clean.get("qid"), state, issues)
        rows.append(row)
        clean_occs.append(clean)
        if why in odd:
            odd[why].append((row, given))
    for why, what in ((UNCLEAR, "left undated (write BC, AD or BP)"), (DOTTED, "left undated (write 10,500 or 10500)"), (LATER, "kept, but may need another era")):
        if odd[why]:
            row, given = odd[why][0]
            more = f", as {'does' if len(odd[why]) == 2 else 'do'} {len(odd[why]) - 1} more" if len(odd[why]) > 1 else ""
            issues.append(f"{who}the date of {row['site'][:80]}, {given}, {why}{more}, so it was {what}.")
    undated = [r for r in rows if r["year"] is None and not any(r is x for x, _ in odd[UNCLEAR] + odd[DOTTED])]
    if not occs:
        issues.append(f"{who}{ok or 'global_occurrences'} is missing or empty, so the app couldn't map the symbol's dates.")
    elif undated:
        first = _text(undated[0]["date"], 60) if not isinstance(undated[0]["date"], (dict, list)) else "an object"
        issues.append(f"{who}{len(undated)} of {len(occs)} occurrences {'has' if len(undated) == 1 else 'have'} no date the app could read "
                      f"(first: {undated[0]['site'][:80]}, {first or 'no date given'}).")
    dated = [r for r in rows if r["year"] is not None]
    earliest = min(dated, key=lambda r: r["year"]) if dated else None
    latest = max(dated, key=lambda r: r["year_to"] if r["year_to"] is not None else r["year"]) if dated else None
    latest_year = (latest["year_to"] if latest["year_to"] is not None else latest["year"]) if latest else None
    countries: dict = {}
    for r in rows:
        if r.get("country"):
            countries.setdefault(r["country"].casefold(), r["country"])
    countries = list(countries.values())

    datum = None
    xk, xv = _pick(d, *DATUM_KEYS)
    if xk is not None:
        years, why = read_date(xv)
        datum = {"text": _text(xv, 300) if not isinstance(xv, (dict, list)) else _bounded(xv, [20, 600]),
                 "year": _sig(years[0]) if years else None, "year_label": year_label(years[0]) if years else None,
                 "differs_by_years": None}
        if years is None:
            issues.append(f"{who}{xk} {_date_text(xv)} {why}.")
        elif earliest:
            diff = abs(years[0] - earliest["year"])
            datum["differs_by_years"] = _sig(diff)
            if diff > 500:
                issues.append(f"{who}{xk} ({year_label(years[0])}) differs from the earliest dated occurrence ({earliest['site']}, "
                              f"{earliest['year_label']}) by {_fmt(diff)} years.")
    elif earliest and standalone:
        issues.append(f"{who}earliest_known_datum is missing; the earliest dated occurrence is {earliest['site']} ({earliest['year_label']}).")

    yk, dual_raw = _pick(d, *DUAL_KEYS)
    dual = _keys(dual_raw) if isinstance(dual_raw, dict) else (d if yk is None else {})
    sides = {}
    for side, keys in (("orthodox", ORTHODOX_KEYS), ("alternative", ALTERNATIVE_KEYS)):
        k, v = _pick(dual, *keys)
        sides[side] = _bounded(v, [200, 8000]) if k is not None and _present(v) else None
    if standalone or yk is not None:
        for side, desc in (("orthodox", "the Orthodox Academic Model"), ("alternative", "the Alternative / Esoteric / Deep Antiquity Model")):
            if sides[side] is None:
                issues.append(f"{who}{yk or 'dual_paradigm_analysis'} has no {side} side; the skill asks for {desc} for every symbol.")

    linked = find_site is not None
    result = {"symbol_id": symbol_id, "occurrences": rows, "dated": len(dated), "undated": len(rows) - len(dated),
              "earliest": {"site": earliest["site"], "year": earliest["year"], "year_label": earliest["year_label"]} if earliest else None,
              "latest": {"site": latest["site"], "year": latest_year, "year_label": year_label(latest_year)} if latest else None,
              "span_years": _sig(latest_year - earliest["year"]) if earliest else None,
              "countries": len(countries), "country_list": countries, "earliest_known_datum": datum,
              "dual_paradigm": {"orthodox": sides["orthodox"] is not None, "alternative": sides["alternative"] is not None},
              "sites_matched": [{"site": r["site"], "site_id": r["site_link"]["site_id"]} for r in rows if r.get("site_link")] if linked else None,
              "sites_unmatched": [r["site"] for r in rows if not r.get("site_link")] if linked else None,
              "assumptions": ["Years are astronomical (1 BC = 0); a date range counts from its earlier end; BP counts back from 1950."]}
    ak, av = _pick(d, *ANOMALY_KEYS)
    anomalies = _list([av] if isinstance(av, str) else av, f"{who}{ak or 'open_anomalies'}", issues)
    dual_payload = None
    if any(sides.values()) or yk:
        dual_payload = {**(_extras(dual, set(ORTHODOX_KEYS + ALTERNATIVE_KEYS), (300, 10000)) if dual is not d else {}),
                        "orthodox": sides["orthodox"], "alternative": sides["alternative"]}
    payload = _extras(d, set(SYMBOL_ID_KEYS + OCC_KEYS + DATUM_KEYS + DUAL_KEYS + ANOMALY_KEYS + ("geometry",))
                      | (set(ORTHODOX_KEYS + ALTERNATIVE_KEYS) if dual is d else set()))
    payload.update({k: v for k, v in {
        "symbol_id": symbol_id, "geometry": _bounded(d.get("geometry"), [200, 8000]) if not _empty(d.get("geometry")) else None,
        "global_occurrences": clean_occs or None, "earliest_known_datum": datum["text"] if datum else None,
        "dual_paradigm_analysis": dual_payload, "open_anomalies": _bounded(anomalies, [400, 20000]) or None,
    }.items() if v is not None})
    return payload, [{"kind": "symbols", "result": result}]


def _has_occurrences(d) -> bool:
    return isinstance(d, dict) and _pick(_keys(d), *OCC_KEYS)[0] is not None


def _catalogs(d: dict):
    k, v = _pick(d, *CATALOG_KEYS)
    if isinstance(v, list) and any(_has_occurrences(x) for x in v):
        return k, [x for x in v if isinstance(x, dict)]
    return None, None


def _symbols(obj, issues: list, find_site=None, where: str = "", standalone: bool = True) -> tuple[dict, list]:
    d = _flatten(_keys(obj), "symbolic_and_textual_links")
    ck, cats = _catalogs(d)
    if cats and not _has_occurrences(d):
        payload, checks = _extras(d, {ck, "symbolic_and_textual_links"}), []
        payload[ck] = []
        for i, cat in enumerate(_list(cats, _p(where, ck)[:-1], issues, 10)):
            p, c = _one_symbol(cat, issues, find_site, f"{_p(where, ck)[:-1]}[{i}]", standalone)
            payload[ck].append(p)
            checks += c
        return payload, checks
    return _one_symbol(d, issues, find_site, where, standalone)


@_safe
def symbols(obj: dict, issues: list, find_site=None) -> tuple[dict, list]:
    """For the universal-symbol-tracer: parsed dates, earliest and latest occurrence, span, countries, links to known sites.
    find_site(name, qid) -> {"site_id", "name", "lat", "lon"} | None is the app's site lookup."""
    return _symbols(obj, issues, find_site)


# ---------------------------------------------------------------- 5. archaeological-intelligence-orchestrator
DOSSIER_KEYS = {
    "site_or_artifact_id": ("site_or_artifact_id", "site_id", "artifact_id", "designation", "site", "id"),
    "geological_baseline": ("geological_baseline", "geology", "geological"),
    "engineering_physics": ("engineering_physics", "engineering", "structural_physics"),
    "metrology_and_tooling": ("metrology_and_tooling", "metrology", "archaeometry", "materials_and_metrology"),
    "archaeoastronomy": ("archaeoastronomy", "astronomy", "archaeo_astronomy"),
    "symbolic_and_textual_links": ("symbolic_and_textual_links", "symbolic_links", "symbols", "textual_links"),
    "dual_paradigm_scorecard": ("dual_paradigm_scorecard", "scorecard", "dual_paradigm"),
    "key_anomalies": ("key_anomalies", "anomalies", "open_anomalies"),
}
TEXTUAL_TOP_KEYS = ("textual_parity", "textual_and_esoteric_parity", "esoteric_parity")
SYMBOL_HINTS = ("glyph", "symbol", "occurrence", "motif", "petroglyph", "iconograph", "geometry", "parallel", "epigraph", "catalog")
TEXT_HINTS = ("text", "source", "myth", "tradition", "esoteric", "parity", "hero", "sage", "king_list", "literature", "scripture")
MODEL_KEYS = {
    "orthodox_model": ("orthodox_model", "orthodox", "orthodox_academic_model", "mainstream_model", "mainstream"),
    "alternative_model": ("alternative_model", "alternative", "alternative_deep_antiquity_model", "deep_antiquity_model"),
}
MODEL_FIELDS = {
    "orthodox_model": ("hypothesis", "mechanism", "supporting_evidence", "unresolved_paradoxes", "feasibility_score"),
    "alternative_model": ("hypothesis", "ancient_sources", "supporting_anomalies", "open_testable_questions", "feasibility_score"),
}
SCORE_KEYS = ("feasibility_score", "feasibility", "score", "probability")


def _symbol_phases(sec) -> tuple[bool, bool]:
    """Whether symbolic_and_textual_links carries phase 5 (symbols) and phase 6 (texts); without telling keys, both."""
    if not _present(sec):
        return False, False
    if not isinstance(sec, dict):
        return True, True
    keys = [k for k, v in _keys(sec).items() if not _empty(v)]
    sym = any(h in k for k in keys for h in SYMBOL_HINTS)
    txt = any(h in k for k in keys for h in TEXT_HINTS)
    return (sym, txt) if (sym or txt) else (True, True)


def _score(v, field: str, issues: list, scale=1):
    x, readable = _on_scale(v, scale)
    if readable and x is None:
        return None
    if x is None:
        issues.append(f"{field} {_shown(v)} isn't a number from 0 to 1.")
        return None
    if not 0 <= x <= 1:
        issues.append(f"{field} {_fmt(x)} is outside 0 to 1; clamped to {0 if x < 0 else 1}.")
        return float(0 if x < 0 else 1)
    return _sig(x, 4)


def _is_score(v) -> bool:
    return isinstance(v, (int, float)) or (isinstance(v, str) and bool(re.fullmatch(r"\s*[-+]?[\d.,]+\s*(?:%|(?:/|out of)\s*\d+)?\s*", v)))


def _scorecard(sc, top: dict, issues: list):
    src = _keys(sc) if isinstance(sc, dict) else {}
    if not src and any(_pick(top, *keys)[0] for keys in MODEL_KEYS.values()):
        src = top
    if not src:
        issues.append("dual_paradigm_scorecard (phase 7) is missing; the skill asks for orthodox_model and alternative_model, "
                      "each with a feasibility score from 0 to 1.")
    payload, result = {}, {}
    given = [_pick(src, *keys)[1] for keys in MODEL_KEYS.values()]
    scale = _score_scale([_pick(_keys(v), *SCORE_KEYS)[1] if isinstance(v, dict) else v if _is_score(v) else None for v in given],
                         "dual_paradigm_scorecard", issues)
    for name, keys in MODEL_KEYS.items():
        side = name.split("_")[0]
        k, v = _pick(src, *keys)
        field = f"dual_paradigm_scorecard.{k or name}"
        entry = {"present": k is not None, "feasibility_score": None, "hypothesis": None, "fields_missing": list(MODEL_FIELDS[name])}
        result[side] = entry
        if k is None:
            fk, fv = _pick(src, f"{side}_feasibility_score", f"{side}_feasibility", f"{side}_score")
            if fk:
                entry["feasibility_score"] = _score(fv, f"dual_paradigm_scorecard.{fk}", issues)
            elif src:
                issues.append(f"dual_paradigm_scorecard has no {name}; the skill asks for both models with a feasibility score from 0 to 1.")
            continue
        if isinstance(v, dict):
            m = _keys(v)
            sk, sv = _pick(m, *SCORE_KEYS)
            if sk:
                entry["feasibility_score"] = _score(sv, f"{field}.{sk}", issues, scale)
            else:
                issues.append(f"{field} has no feasibility_score from 0 to 1.")
            entry["hypothesis"] = _text(_pick(m, "hypothesis", "summary", "model")[1], 500)
            entry["fields_missing"] = [f for f in MODEL_FIELDS[name] if _empty(m.get(f)) and not (f == "feasibility_score" and sk)]
            payload[name] = {**_extras(m, set(SCORE_KEYS), (400, 20000)), "feasibility_score": entry["feasibility_score"]}
        elif _is_score(v):
            entry["feasibility_score"] = _score(v, field, issues, scale)
            entry["fields_missing"] = [f for f in MODEL_FIELDS[name] if f != "feasibility_score"]
            payload[name] = {"feasibility_score": entry["feasibility_score"]}
        else:
            entry["hypothesis"] = _text(v, 500)
            payload[name] = {"hypothesis": entry["hypothesis"]}
            issues.append(f"{field} has no feasibility_score from 0 to 1.")
    if src is not top:
        payload.update(_extras(src, {k for keys in MODEL_KEYS.values() for k in keys}, (400, 20000)))
    return payload, result


def dossier_name(obj) -> str | None:
    """The site or artifact a dossier says it covers."""
    d = _keys(obj)
    if not any(_pick(d, *keys)[0] for keys in DOSSIER_KEYS.values()) and isinstance(d.get("dossier"), dict):
        d = _keys(d["dossier"])
    named = _pick(d, *DOSSIER_KEYS["site_or_artifact_id"])[1]
    return _text(_pick(_keys(named), "id", "name", "designation")[1] if isinstance(named, dict) else named, 200)


@_safe
def orchestrator(obj: dict, issues: list, find_site=None, sky_check=None) -> tuple[dict, list]:
    """For the archaeological-intelligence-orchestrator: which of the seven phases the dossier covers, each specialist's
    recomputation on its section, the sky check on the archaeoastronomy section, and the dual-paradigm scorecard.
    sky_check(section, issues) -> list of checks is the app's alignment recomputation (e.g. app.skills.archaeo_checks)."""
    d = _keys(obj)
    if not any(_pick(d, *keys)[0] for keys in DOSSIER_KEYS.values()) and isinstance(d.get("dossier"), dict):
        obj = d["dossier"]
        d = _keys(obj)
    originals = {_key(k): v for k, v in obj.items()}
    sec, used = {}, set()
    for canon, keys in DOSSIER_KEYS.items():
        k, v = _pick(d, *keys)
        sec[canon] = v
        used.add(k)
    if isinstance(sec["symbolic_and_textual_links"], list):
        sec["symbolic_and_textual_links"] = {"symbols": sec["symbolic_and_textual_links"]}

    site_id = dossier_name(obj)
    if not site_id:
        issues.append("site_or_artifact_id is missing; the dossier should name the site or artifact it covers.")

    sym5, txt6 = _symbol_phases(sec["symbolic_and_textual_links"])
    present = {1: _present(sec["geological_baseline"]), 2: _present(sec["engineering_physics"]),
               3: _present(sec["metrology_and_tooling"]), 4: _present(sec["archaeoastronomy"]), 5: sym5,
               6: txt6 or any(_present(d.get(k)) for k in TEXTUAL_TOP_KEYS),
               7: _present(sec["dual_paradigm_scorecard"]) or any(_present(_pick(d, *keys)[1]) for keys in MODEL_KEYS.values())}
    gotcha = not present[1] and (present[4] or present[5])
    if gotcha:
        issues.append("geological_baseline (phase 1) is missing although the dossier tests archaeoastronomy or symbols; the skill says "
                      "never to skip it, because alignments or motifs on bedrock that isn't chronologically bounded create false correlations.")
    missing = [n for n, ok in present.items() if not ok]
    listed = [n for n in missing if not (n == 1 and gotcha) and n != 7]  # phase 7 gets its own scorecard issue
    if listed:
        where = {6: "textual references in symbolic_and_textual_links"}
        issues.append("The dossier has nothing for " + ", ".join(f"phase {n} ({where.get(n, PHASES[n - 1]['key'])})" for n in listed) + ".")

    payload: dict = {"site_or_artifact_id": site_id}
    sub: list = []
    for canon, fn, extra in (("geological_baseline", _weathering, {}), ("engineering_physics", _engineering, {}),
                             ("metrology_and_tooling", _archaeometry, {"require_matrix": False})):
        v = sec[canon]
        if not _present(v):
            continue
        if not isinstance(v, dict):
            issues.append(f"{canon} is {'text' if isinstance(v, str) else 'a list'} rather than an object, so the app couldn't "
                          "recompute anything in it.")
            payload[canon] = _bounded(v, [400, 20000])
            continue
        payload[canon], checks = fn(v, issues, where=canon, **extra)
        sub.extend(checks)

    astro = sec["archaeoastronomy"]
    if _present(astro):
        payload["archaeoastronomy"] = _bounded(astro, [1500, 40000])
        if callable(sky_check):
            raw_astro = next((originals[k] for k in DOSSIER_KEYS["archaeoastronomy"] if k in originals), astro)
            try:
                got = sky_check(raw_astro, issues)
            except Exception as exc:  # noqa: BLE001 - the sky engine must not break filing
                issues.append(f"The sky check couldn't run on archaeoastronomy ({type(exc).__name__}).")
                got = []
            sub.extend(c for c in (got if isinstance(got, list) else [])[:10] if isinstance(c, dict) and "kind" in c)

    syms = sec["symbolic_and_textual_links"]
    if isinstance(syms, dict) and (_has_occurrences(syms) or _catalogs(_keys(syms))[0]):
        payload["symbolic_and_textual_links"], checks = _symbols(syms, issues, find_site, where="symbolic_and_textual_links",
                                                                 standalone=False)
        sub.extend(checks)
    elif _present(syms):
        payload["symbolic_and_textual_links"] = _bounded(syms, [1500, 40000])
    for k in TEXTUAL_TOP_KEYS:
        if _present(d.get(k)):
            payload[k] = _bounded(d[k], [600, 20000])

    sc_payload, scores = _scorecard(sec["dual_paradigm_scorecard"], d, issues)
    if sc_payload:
        payload["dual_paradigm_scorecard"] = sc_payload
    ak = next((k for k in DOSSIER_KEYS["key_anomalies"] if k in d), "key_anomalies")
    av = sec["key_anomalies"]
    anomalies = _bounded(_list([av] if isinstance(av, str) else av, ak, issues), [600, 40000]) or []
    if anomalies:
        payload["key_anomalies"] = anomalies
    payload["phases_present"] = [n for n, ok in present.items() if ok]
    payload.update(_extras(d, used | set(TEXTUAL_TOP_KEYS) | {"dossier"} | {k for keys in MODEL_KEYS.values() for k in keys}))

    summary = {"site_or_artifact_id": site_id,
               "phases": [{**ph, "present": present[ph["n"]]} for ph in PHASES],
               "present": [n for n, ok in present.items() if ok], "missing": missing,
               "scores": {"orthodox": scores["orthodox"]["feasibility_score"], "alternative": scores["alternative"]["feasibility_score"]},
               "key_anomalies": len(anomalies), "sub_checks": [c["kind"] for c in sub]}
    return payload, [{"kind": "dossier", "result": summary}, *sub, {"kind": "scorecard", "result": scores}]


SKILL_CHECKS = {
    SKILL_NAMES["engineering"]: engineering,
    SKILL_NAMES["weathering"]: weathering,
    SKILL_NAMES["archaeometry"]: archaeometry,
    SKILL_NAMES["symbols"]: symbols,
    SKILL_NAMES["orchestrator"]: orchestrator,
}

# For app.skills.split_report: the sections a skill may write as separate JSON blocks, and the key a bare list belongs under,
# recognised by the fields of its entries.
SECTION_KEYS = {
    SKILL_NAMES["engineering"]: set(BLOCK_LIST_KEYS + TOOL_WEAR_KEYS),
    SKILL_NAMES["weathering"]: set(DISSOLUTION_KEYS + DIFFUSION_KEYS + VP_KEYS),
    SKILL_NAMES["archaeometry"]: set(METROLOGY_KEYS + PROCESS_KEYS + HYPOTHESIS_KEYS + TOOL_WEAR_KEYS),
    SKILL_NAMES["orchestrator"]: {k for keys in DOSSIER_KEYS.values() for k in keys},
}
LIST_FIELDS = {
    SKILL_NAMES["engineering"]: [("blocks", set(MASS_T_KEYS + MASS_KG_KEYS + MASS_BARE_KEYS + VOLUME_KEYS))],
    SKILL_NAMES["weathering"]: [("vp_profiles", {"vp_m_s", "vp", "vp_km_s"})],
    SKILL_NAMES["archaeometry"]: [("composition", {"material", "alloy", "metal"})],
    SKILL_NAMES["symbols"]: [("symbols", set(OCC_KEYS)), ("global_occurrences", set(SITE_KEYS + DATE_KEYS))],
    SKILL_NAMES["astronomy"]: [("alignments", {"star"})],
}
