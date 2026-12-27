"""What the stones and metals of ancient structures are like: density, strength, porosity, make-up, each figure with its source.

One read-only file (seed/physical/materials.json, made by scripts/build_physical.py), read on first use. A stone that was
tested uses its own figures. A stone that wasn't borrows from its nearest tested relatives, and every such figure is
labelled "Estimate from a similar stone". No relative, no figure: the answer is then None, never a guess."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from app.sites import fold

PATH = Path(__file__).resolve().parents[1] / "seed" / "physical" / "materials.json"
G = 9.81
ROCKS = ("limestone", "marble", "travertine", "sandstone", "greywacke", "quartzite", "granite", "granodiorite", "gneiss", "rhyolite", "andesite", "basalt", "tuff")  # kinds that may borrow from their own kind
VAGUE = ("unspecified_stone", "mixed_hard_stones")  # these two and the stand-ins are never what a person means
# Names of a stone that are really names of a place or a rock layer: the rock that is named beside them wins.
PLACES = ("mokattam", "tura", "member ii", "member iii", "abo marw", "homrit", "silsila", "gebel el silsila", "hammamat", "gebel ahmar", "gebel el ahmar", "rumiqolqa", "rano raraku")
ORIGIN = ("from", "of", "in")
NEARBY = ("near", "nearby", "beside", "next", "by", "at", "on", "onto", "under", "over", "above", "below", "behind", "against", "between", "around", "inside", "outside", "opposite", "toward", "along", "for", "with", "to", "into", "through", "across", "facing", "where")
ONLY_PART = ("like", "lined", "faced", "clad", "cased", "capped", "topped", "paved", "tempered", "coated", "filled", "inlaid")  # "granite-lined": not what the thing itself is made of
# What a strength is read from, best first. A pulling test stands in for bending, which it usually understates; the answer's "test" says which it was.
STRENGTH = {("crush", False): (("ucs_dry", "ucs"),), ("crush", True): (("ucs_saturated",),),
            ("bend", False): (("flexural_dry",), ("tensile_dry",)), ("bend", True): (("flexural_saturated",), ("tensile_saturated",))}
FIGURES = ("bulk_density", "grain_density", "porosity", "ucs_dry", "ucs_saturated", "ucs", "tensile_dry", "tensile_saturated", "flexural_dry", "flexural_saturated",
           "youngs_modulus", "p_wave", "mohs", "water_absorption", "thermal_expansion")

_lock = threading.Lock()
_loaded: Materials | None = None


def _words(text) -> str:
    return " ".join(w[:-1] if len(w) > 4 and w.endswith("s") else w for w in fold(text if isinstance(text, str) else "").split())


class Materials:
    def __init__(self, data: dict):
        self.about, self.sources, self.stones = data["about"], data["sources"], data["stones"]
        self.sites = data["sites"]
        self.stone = {m["id"]: m for m in self.stones}
        self.rock: dict[str, list] = {}
        self.phrases: dict[str, str] = {}
        for m in self.stones:
            for r in [*m.get("rows", []), *m.get("composition", [])]:
                r.setdefault("check", "unconfirmed")
            self.rock.setdefault(m["rock"], []).append(m)
            general = is_general(m)
            names = [m["id"].removesuffix("_generic").removesuffix("_class").replace("_", " ")]
            if not general:
                plain = m["name"].split("(")[0].split(",")[0]
                names += [*m.get("aliases", []), *([plain] if len(plain.split()) > 1 else [])]
            if m["id"] not in VAGUE and "(stand-in)" not in m["name"]:
                for n in names:
                    if general or _words(n) not in self.phrases:
                        self.phrases[_words(n)] = m["id"]
        self.longest_first = sorted((p for p in self.phrases if p), key=lambda p: (-len(p), p))
        self.by_qid = {s["qid"]: s for s in self.sites if s.get("qid")}
        self.by_name = {fold(s["name"]): s for s in self.sites}
        self.used_at: dict[str, list] = {}
        for s in self.sites:
            for x in s.get("stones", []):
                self.used_at.setdefault(x["id"], []).append((s, x))


def load() -> Materials:
    global _loaded
    if _loaded is None:
        with _lock:
            if _loaded is None:
                _loaded = Materials(json.loads(PATH.read_text(encoding="utf-8")))
    return _loaded


def _mentions(piece: str) -> list[dict]:
    """Every stone or kind of rock named in a few words, in order, the longest name first where names overlap."""
    lib, found, taken = load(), [], set()
    rocks = {_words(r.replace("_", " ")): r for r in lib.rock}
    for name in sorted({*lib.longest_first, *rocks}, key=lambda n: (-len(n), n)):
        for m in re.finditer(rf"(?<!\S){re.escape(name)}(?!\S)", piece):
            if taken.isdisjoint(range(*m.span())):
                taken.update(range(*m.span()))
                stone = lib.stone.get(lib.phrases.get(name, ""))
                before, after = piece[:m.start()].split()[-1:], piece[m.end():].split()[:1]
                found.append({"at": m.span(), "name": name, "stone": stone, "rock": (stone["id"] if stone["rock"] == "metal" else stone["rock"]) if stone else rocks[name], "place": name in PLACES,
                              "quarry": after and after[0] in ("quarry", "quarrie"), "not": before and before[0] in ("not", "no", "non") or after and after[0] in ONLY_PART})
    return sorted((m for m in found if not m["not"]), key=lambda m: m["at"])


def _own_stone(text) -> tuple[list[dict], bool]:
    """(what the object itself is said to be made of, whether that is settled). The object comes first in a phrase, so its
    own words count before "from Tura" or "in granite", and words after "near", "at" or "on" are about something else."""
    pieces, side = [], False
    for part in re.split(r"[,;:()\[\]/|]+", text.lower() if isinstance(text, str) else ""):
        words = re.split(rf"(?<!\S)({'|'.join(ORIGIN + NEARBY)})(?!\S)", _words(part))
        side = False
        for i in range(0, len(words), 2):
            side = side or (i > 0 and words[i - 1] in NEARBY)
            if words[i].strip() and not side:
                pieces.append(_mentions(words[i]))
    said = [m for p in pieces for m in p]
    lead = next(([m for m in p if not m["place"] and not m["quarry"]] for p in pieces if any(not m["place"] and not m["quarry"] for m in p)), None)
    if lead is None:  # only a place, or only "the granite quarry"
        lead = [m for m in said if m["place"]] or [m for m in said if m["quarry"]]
        return lead, len({m["rock"] for m in lead}) == 1
    first = next(p for p in pieces if p)
    if len({m["rock"] for m in lead}) > 1 and all(a["at"][1] + 1 == b["at"][0] for a, b in zip(lead, lead[1:])):
        lead = lead[-1:]  # "andesite tuff" is a tuff
    settled = len({m["rock"] for m in lead}) == 1 and not (first is not lead and all(m["place"] for m in first) and lead[0]["rock"] not in {m["rock"] for m in first} and not any(m in first for m in lead))
    return lead + [m for m in said if settled and m["rock"] == lead[0]["rock"] and m not in lead], settled


def named(text) -> tuple[dict | None, str]:
    """(the stone on file that a phrase names, the words that name it). (None, "") when none is named, or when it could be either of two."""
    found, settled = _own_stone(text)
    found = [m for m in found if m["stone"]]
    if not settled or not found:
        return None, ""
    best = max(found, key=lambda m: len(m["name"]))
    return best["stone"], best["name"]


def find(text) -> dict | None:
    """The stone or metal an object is made of: "Assiut limestone" isn't just "limestone", and a granite beam at a sandstone quarry stays granite."""
    return named(text)[0]


def unsure(text) -> str | None:
    """The question to ask when a phrase names two stones and doesn't say which one the object is made of."""
    found, settled = _own_stone(text)
    rocks = list(dict.fromkeys(m["rock"].replace("_", " ") for m in found))
    return None if settled or len(rocks) < 2 else f"This names more than one stone ({' and '.join(rocks)}). Say which one the piece itself is made of."


# ---------------------------------------------------------------- one figure
def _own(m: dict, props: tuple) -> list[dict]:
    """Rows that can go into a sum: a printed unit and at least one number."""
    return [r for r in m.get("rows", []) if r["p"] in props and r.get("unit") and any(r.get(k) is not None for k in ("min", "typ", "max"))]


def _span(rows: list[dict]) -> tuple[float, float]:
    xs = [r[k] for r in rows for k in ("min", "typ", "max") if r.get(k) is not None]
    return min(xs), max(xs)


def _relatives(m: dict, props: tuple) -> list[dict]:
    """Tested stones to borrow from: the researchers' picks, then the same kind of rock, then the picks' kinds of rock."""
    lib = load()
    picks = [lib.stone[i] for i in m.get("stand_ins", []) if i in lib.stone]
    rocks = [r for r in dict.fromkeys([m["rock"], *(p["rock"] for p in picks)]) if r in ROCKS]
    for group in ([] if is_general(m) else [p for p in picks if not is_general(p)], *(lib.rock[r] for r in rocks)):
        got = [x for x in group if x is not m and _own(x, props)]
        if got:
            return got
    return []


def is_general(m: dict) -> bool:
    """A kind of rock ("limestone") and not one quarry's stone."""
    return m["id"].endswith(("_generic", "_class"))


def _answer(m: dict, props: tuple) -> dict | None:
    rows, frm = _own(m, props), [m["id"]]
    borrowed = not rows or is_general(m)
    if borrowed:
        near = _relatives(m, props)
        frm = [*(frm if rows else []), *(x["id"] for x in near)]
        rows = [*rows, *(r for x in near for r in _own(x, props))]
        if not rows:
            return None
    low, high = _span(rows)
    typ = rows[0]["typ"] if len(rows) == 1 and rows[0].get("typ") is not None else None
    n = len(frm)
    label = ("General figure for this material" if all(r["match"] == "generic" for r in rows) else "Measured on this material") if not borrowed else f"General figure for this rock: the range of {n} on file" if is_general(m) and n > 1 else "General figure for this rock" if is_general(m) \
        else "Estimate from a similar stone" if n == 1 else f"Estimate from a similar stone: the range of {n}"
    return {"low": low, "high": high, "typical": typ, "unit": rows[0]["unit"], "estimate": borrowed, "label": label, "from": frm,
            "names": [load().stone[i]["name"] for i in frm], "property": rows[0]["p"], "test": _tested({r["p"].split("_")[0] for r in rows}), "sources": list(dict.fromkeys(r["src"] for r in rows)),
            "checked": all(r["check"] != "unconfirmed" for r in rows), "quoted": any(r["basis"] == "secondhand" for r in rows)}


def _tested(props: set) -> str | None:
    """What was done to the samples: crushed, bent, or pulled apart (for stone, by splitting a disc). A pulling test is not a bending test."""
    return "crush" if props == {"ucs"} else "bend and pull" if props == {"flexural", "tensile"} else "bend" if props == {"flexural"} else "pull" if props == {"tensile"} else None


def value(stone_id: str, prop: str) -> dict | None:
    """One property of one stone: its own tests, or its relatives' with "estimate": True. ucs_dry also takes tests that didn't say dry or wet."""
    m = load().stone.get(stone_id)
    return _answer(m, ("ucs_dry", "ucs") if prop == "ucs_dry" else (prop,)) if m else None


def _wet_share(rock: str, kind: str) -> tuple[float, float, int] | None:
    """How much strength this kind of rock keeps when soaked, from the stones tested both ways."""
    shares = []
    for m in load().rock.get(rock, []):
        for dry, wet in zip(STRENGTH[kind, False], STRENGTH[kind, True]):
            d, w = _own(m, dry), _own(m, wet)
            if d and w:
                shares.append(sum(_span(w)) / sum(_span(d)))
                break
    return (min(shares), max(shares), len(shares)) if len(shares) > 1 else None


def strength(stone_id: str, kind: str, wet: bool = False) -> dict | None:
    """Crushing ("crush") or bending ("bend") strength in MPa, dry or soaked."""
    m = load().stone.get(stone_id)
    if m is None:
        return None
    for props in STRENGTH[kind, wet]:
        if _own(m, props):
            return _answer(m, props)
    borrowed = _answer(m, tuple(p for props in STRENGTH[kind, wet] for p in props))  # a near stone's tensile test beats a far stone's bending test
    if wet:
        dry, share = strength(stone_id, kind), _wet_share(m["rock"], kind)
        if dry and share and not (dry["estimate"] and borrowed):
            return {**dry, "low": round(dry["low"] * share[0], 3), "high": round(dry["high"] * share[1], 3), "typical": None, "estimate": True,
                    "label": f"Estimate: the dry figure times the share {share[2]} similar stones keep when soaked ({share[0]:.0%} to {share[1]:.0%})"}
    return borrowed


# ---------------------------------------------------------------- beams and columns
def beam(span_m: float, depth_m: float, density: tuple, width_m: float | None = None, load_t: float | None = None) -> dict:
    """Greatest bending stress in MPa in a beam resting on two supports, from its own weight and any load spread evenly along it."""
    def stress(rho):
        own = 3 * rho * 1000 * G * span_m ** 2 / (4 * depth_m)
        return (own + (3 * load_t * 1000 * G * span_m / (4 * width_m * depth_m ** 2) if load_t and width_m else 0)) / 1e6
    return {"low": stress(density[0]), "high": stress(density[1])}


def column(height_m: float, density: tuple, area_m2: float | None = None, load_t: float | None = None) -> dict:
    """Pressure in MPa at the foot of a column, from its own weight and any load it carries."""
    carried = load_t * 1000 * G / area_m2 if load_t and area_m2 else 0
    return {"low": (density[0] * 1000 * G * height_m + carried) / 1e6, "high": (density[1] * 1000 * G * height_m + carried) / 1e6}


def verdict(stress: tuple, strong: dict | None) -> str:
    if strong is None:
        return "no figure"
    return "holds" if strong["low"] >= stress[1] else "fails" if strong["high"] < stress[0] else "unclear"


# ---------------------------------------------------------------- pages
def _row(m: dict) -> dict:
    lib = load()
    return {"id": m["id"], "name": m["name"], "rock": m["rock"], "density": value(m["id"], "bulk_density"), "crush": strength(m["id"], "crush"),
            "crush_wet": strength(m["id"], "crush", wet=True), "own_tests": len(m.get("rows", [])), "sites": len(lib.used_at.get(m["id"], []))}


def listing(q: str | None = None, limit: int = 200, offset: int = 0) -> dict:
    lib, words = load(), fold(q).split()
    rows = [m for m in lib.stones if all(w in fold(" ".join([m["id"], m["name"], m["rock"], m.get("quarry", ""), *m.get("aliases", [])])) for w in words)]
    rows.sort(key=lambda m: (value(m["id"], "bulk_density") is None and strength(m["id"], "crush") is None, -len(lib.used_at.get(m["id"], [])), -len(m.get("rows", [])), m["name"]))
    return {"total": len(rows), "limit": limit, "offset": offset, "items": [_row(m) for m in rows[offset:offset + limit]], "about": lib.about}


def one(stone_id: str) -> dict | None:
    """Everything on one stone: each test with its source, the figures the app uses, and the sites built with it."""
    lib, m = load(), load().stone.get(stone_id)
    if m is None:
        return None
    cited = [r["src"] for r in [*m.get("rows", []), *m.get("composition", [])]] + [s for p in FIGURES for v in [value(stone_id, p)] if v for s in v["sources"]]
    return {**_row(m), "quarry": m.get("quarry"), "aliases": m.get("aliases", []), "note": m.get("note"), "rows": m.get("rows", []), "composition": m.get("composition", []),
            "figures": {p: v for p in FIGURES if (v := value(stone_id, p))},
            "limits": {f"{kind}_{'wet' if wet else 'dry'}": strength(stone_id, kind, wet) for kind in ("crush", "bend") for wet in (False, True)},
            "stand_ins": [{"id": i, "name": lib.stone[i]["name"]} for i in m.get("stand_ins", []) if i in lib.stone],
            "sources": {k: lib.sources[k] for k in dict.fromkeys(cited)}, "units": lib.about["units"],
            "sites": [{"name": s["name"], "qid": s.get("qid"), "role": x.get("role")} for s, x in lib.used_at.get(stone_id, [])]}


def record_of(qid: str | None, name: str | None) -> dict | None:
    lib = load()
    return lib.by_qid.get(qid or "") or lib.by_name.get(fold(name))


def for_site(qid: str | None, name: str | None) -> dict:
    """The stones a site or object is made of, each with the source that names it."""
    rec = record_of(qid, name)
    stones = [{**x, **_row(load().stone[x["id"]])} for x in (rec or {}).get("stones", [])]
    note = None
    if not stones:
        note = "No physical material: this is a text." if rec and rec.get("none") == "no_physical_material" else "No source naming the stone or metal is on file yet."
    return {"stones": stones, "stones_note": note}
