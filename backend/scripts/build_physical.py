"""Turn the researchers' files into seed/physical/*.json, the app's read-only measurements of stone, wear and sound.

    python scripts/build_physical.py path/to/folder [-o seed/physical]

The folder holds materials.json, erosion.json, acoustics.json, acoustics-egypt.json and checked.json, a second reader's
verdict on single figures. Every row keeps its source, method and sample. A row that wasn't re-read is marked
"unconfirmed", which the app shows. Tables whose owners don't allow sharing are left out (LEFT_OUT below).
The same input always gives the same bytes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.sites import fold  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import physical_maps  # noqa: E402
import physical_words  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "seed" / "physical"
LEFT_OUT = {"konietzky2022"}  # marked "only for private and internal use" by its author
CHECKS = ("ok", "corrected", "unconfirmed")

# Words people use for a stone that the researchers' own aliases miss.
MORE_NAMES = {
    "great_pyramid_backing_limestone": ["Giza limestone", "Great Pyramid limestone", "Khufu limestone"], "khafre_backing_limestone": ["Khafre limestone"],
    "menkaure_backing_limestone": ["Menkaure limestone"],
    "aswan_pink_granite": ["Aswan granite", "Aswan red granite", "Aswan rose granite"],
    "globigerina_limestone": ["Globigerina"], "coralline_limestone": ["Coralline"],
    "silsila_sandstone": ["Silsila", "Gebel el-Silsila"], "egyptian_alabaster": ["Egyptian alabaster"],
    "rano_raraku_tuff": ["Rano Raraku"], "tiwanaku_andesite": ["Pumapunku andesite", "Tiwanaku andesite"],
    "cusco_andesite": ["Rumiqolqa"], "hammamat_greywacke": ["Hammamat"], "gebel_ahmar_quartzite": ["Gebel el-Ahmar", "Gebel Ahmar"],
    "homrit_granodiorite": ["Homrit"], "abo_marw_granodiorite": ["Abo Marw"], "allaqi_pink_granite": ["Allaqi granite"],
}
NAMES = {"mokattam_limestone": "Mokattam limestone (Giza bedrock)", "aswan_pink_granite": "Aswan pink granite", "widan_basalt": "Widan el-Faras basalt", "dolerite": "Dolerite (bluestone, pounders)",
         "sarsen": "Sarsen (Stonehenge Stone 58)", "unspecified_stone": "Stone, kind not stated"}
# Aliases that are only a rock's everyday name: they mean the rock in general, not one quarry.
TOO_WIDE = {"travertine", "schist", "siltstone", "slate", "quartzite", "porphyry", "diorite", "syenite", "silcrete", "member i", "giza limestone"}  # Giza limestone means the tested pyramid stone, below


def read(folder: Path, name: str):
    """One of the researchers' files, with the second reader's verdicts put on the rows they concern."""
    data = json.loads((folder / name).read_text(encoding="utf-8"))
    path = folder / "checked.json"
    for c in json.loads(path.read_text(encoding="utf-8")) if path.exists() else []:
        if c["file"] == name:
            put_check(data, c)
    return data


def find_row(data: dict, path: str) -> dict | None:
    """The row a check is about: "measurements[3]", an id such as "E001", or "materials[2].properties[0]"."""
    here = data
    for step in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        if step.startswith("["):
            here = here[int(step[1:-1])]
        elif isinstance(here, dict) and step in here:
            here = here[step]
        else:
            groups = here.values() if isinstance(here, dict) else [here]
            here = next((x for g in groups if isinstance(g, list) for x in g if isinstance(x, dict) and x.get("id") == step), None)
        if here is None:
            return None
    return here if isinstance(here, dict) else None


def hagar(r):
    r["stone"] = "Globigerina limestone tablets (density 1790 kg/m3)"
    r["note"] += " The 31% porosity quoted beside it was measured for another study."


# Corrections that need a sentence and not only a new number.
BY_HAND = {("rates[hagar_qim_outside]", "stone: porosity 31 %"): hagar, ("rates[hagar_qim_outside]", "rain_mm_yr"): lambda r: r["climate"].update(rain_mm_yr=553),
           ("rates[ta_keo_forest_change]", "note: swings"): lambda r: r.update(note="Exposure, not age, set the damage: daily swings are three times larger at cleared Ta Keo than at Beng Mealea, a temple still under forest."),
           ("rates[kerlescan_basins]", "exposure_years"): lambda r: r.update(note="The paper dates the rows to 5,000 to 5,500 years; 5,000 is used here. " + r["note"]),
           ("differences[0]", "values, chamber 20"): lambda r: None}  # sound() takes these from the rows themselves
# What the second reader couldn't settle, said beside the figure.
DOUBTS = {"measurements[54]": "The recording's own notes give no author or date. 2005 is the date of a paper cited beside it.",
          "measurements[50]": "The printed row has one figure too few, so it isn't certain which measure these two are.", "measurements[52]": "The printed row has one figure too few, so it isn't certain which measure these two are.",
          "E049": "Two web pages repeat this figure. Neither names a method or a year."}
# Checks about licences, plans and added stones, dealt with elsewhere in this file, so not worth a warning.
SETTLED = re.compile(r"licence|\(new\)|\(missing row\)|validation|summary|constants|block_depth_m|gaps|differences D3|petra_quarry_east|konietzky")
RANK = {"ok": 0, "corrected": 1, "unconfirmed": 2}


def put_check(data: dict, c: dict) -> None:
    if SETTLED.search(c["path"] + c["field"]):
        return
    m = re.match(r"(\w+)\.composition( \(.*XRF\))?", c["path"])
    row = find_row(data, m[1])["composition"][1 if m[2] else 0] if m else find_row(data, c["path"])
    if m and c["verdict"] == "corrected":
        return  # the Aswan sample's name: see materials()
    if c["path"] in DOUBTS:
        row["caveat"] = DOUBTS[c["path"]]
    if row is None:
        print(f"no row for this check, look at it by hand: {c['file']} {c['path']} {c['field']} ({c['verdict']})", file=sys.stderr)
        return
    if c["verdict"] == "corrected":
        if c["field"] == "measured_calculated_claimed":
            row["caveat"] = "The notes were measured as one average over six rooms. Which room each belongs to was then worked out from the room's size, so this is a calculated result."
            row["measured_calculated_claimed"] = "calculated"
        elif row.get("property") == c["field"] and c["now"] is None:
            row["source"] = "removed"  # the figure belongs to something else
        elif row.get("property") == c["field"]:
            row.update({k: v for k, v in c["now"].items() if k in ("min", "typical", "max", "unit")})
            row["conditions"] = "; ".join(filter(None, [row.get("conditions"), c["now"].get("note")]))
        elif (c["path"], c["field"]) in BY_HAND:
            BY_HAND[c["path"], c["field"]](row)
        elif c["field"] in row:
            row[c["field"]] = c["now"]
        else:
            print(f"not applied, look at it by hand: {c['file']} {c['path']} {c['field']}: {c['was']} -> {c['now']}", file=sys.stderr)
    if "Do not plot it" in c["how_checked"]:
        row["caveat"] = "This is the range for six chambers together. The figure for this room alone is in a paper that couldn't be opened."
    if RANK[c["verdict"]] >= RANK.get(row.get("check"), 0):
        row["check"] = c["verdict"]


def tidy(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def write(path: Path, data: dict) -> None:
    """One item per line, so a change to one stone or room is one line in a diff."""
    parts = []
    for k, v in data.items():
        if isinstance(v, list) and v:
            body = "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in v) + "\n]"
        elif isinstance(v, dict) and v and all(isinstance(x, (dict, list)) for x in v.values()):
            body = "{\n" + ",\n".join(f"{json.dumps(a, ensure_ascii=False)}:{json.dumps(x, ensure_ascii=False, separators=(',', ':'))}" for a, x in v.items()) + "\n}"
        else:
            body = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        parts.append(f"{json.dumps(k)}:{body}")
    path.write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8")


# Stones the second reader found tested after the first reader had listed them as missing. Read in the papers' own tables.
HEMEDA = {"title": "Hemeda & Sonbol 2020: Sustainability problems of the Giza pyramids (Heritage Science 8, CC BY 4.0), Tables 10 to 14", "url": "https://doi.org/10.1186/s40494-020-0356-9", "year": 2020}
KNEZ = {"title": "Knez and others 2025 (Acta Carsologica 54(1), CC BY 4.0)", "url": "https://dlib.si/stream/URN:NBN:SI:DOC-KYNKTD2J/4c467680-61c2-4ebc-9535-34496cc8749f/TEXT", "year": 2025}


def tested(prop, lo, hi, unit, n=None, cond=None, typ=None):
    return {"property": prop, "min": lo, "typical": typ, "max": hi, "unit": unit, "n": n, "match": "monument", "conditions": cond, "source": "hemeda2020", "basis": "read", "check": "ok"}


CORE = "fallen fragments of backing blocks; 50 mm cores; the paper doesn't say dry or wet"
GIZA_STONES = [
    {"id": "great_pyramid_backing_limestone", "name": "Great Pyramid backing blocks (Giza limestone)", "rock_type": "limestone", "quarry": "Giza plateau, Mokattam Formation", "aliases": [], "proxy_ids": [],
     "notes": "Soft, porous stone from the pyramid itself: lighter and weaker than most limestones on file. The paper's two strength tables don't agree at the low end, so both are shown.",
     "properties": [tested("bulk_density", 1.99, 2.21, "g/cm3", 3, "printed as unit weight", 2.107), tested("porosity", 23, 25, "%", 3, "all pores"), tested("porosity", 21.2, 22.99, "%", 3, "open pores"),
                    tested("water_absorption", 14.81, 16.76, "wt%", 3), tested("ucs", 12.14, 15.16, "MPa", 5, CORE), tested("ucs", 10.2, 15.23, "MPa", None, "Table 12 of the same paper; it doesn't agree with the text at the low end"),
                    tested("tensile_dry", 1.99, 3.71, "MPa", None, "splitting test; the paper doesn't say dry or wet"), tested("youngs_modulus", 14.1, 15.182, "GPa", 3, "the paper prints a mean of 12.74, which these three rows don't give"),
                    tested("p_wave", 3880, 6340, "m/s", None, "a very wide range; the top is high for stone this porous")],
     "composition": [{"kind": "minerals_%", "values": {"sample EGP101": {"calcite": 88.83, "dolomite": 1.23, "insoluble": 9.94}, "EGP102": {"calcite": 93.27, "dolomite": 1.09, "insoluble": 5.64},
                                                       "EGP103": {"calcite": 89.63, "dolomite": 1.74, "insoluble": 8.63}}, "n": 3, "source": "knez2025", "conditions": None, "basis": "read", "check": "ok"}]},
    {"id": "khafre_backing_limestone", "name": "Khafre pyramid backing blocks", "rock_type": "limestone", "quarry": "Giza plateau, Mokattam Formation", "aliases": [], "proxy_ids": [], "notes": None, "composition": [],
     "properties": [tested("bulk_density", 2.25, 2.31, "g/cm3", 3), tested("porosity", 21, 24, "%", 3, "all pores"), tested("porosity", 19.01, 22.02, "%", 3, "open pores"), tested("ucs", 12.1, 17.8, "MPa", None, CORE),
                    tested("tensile_dry", 1.79, 3.71, "MPa", None, "splitting test; the paper doesn't say dry or wet"), tested("youngs_modulus", 12.6, 14.98, "GPa", 3)]},
    {"id": "menkaure_backing_limestone", "name": "Menkaure pyramid backing blocks", "rock_type": "limestone", "quarry": "Giza plateau, Mokattam Formation", "aliases": [], "proxy_ids": [], "notes": None, "composition": [],
     "properties": [tested("bulk_density", 2.05, 2.11, "g/cm3", 3), tested("porosity", 29, 33, "%", 3, "all pores"), tested("porosity", 27.08, 29.3, "%", 3, "open pores"), tested("ucs", 10.2, 13.08, "MPa", None, CORE),
                    tested("tensile_dry", 2.23, 2.98, "MPa", None, "splitting test; the paper doesn't say dry or wet")]},
]


def materials(folder: Path) -> dict:
    d = read(folder, "materials.json")
    d["sources"].update({"hemeda2020": HEMEDA, "knez2025": KNEZ})
    d["materials"] += GIZA_STONES
    byid = {m["id"]: m for m in d["materials"]}
    byid["mokattam_limestone"]["proxy_ids"] = [m["id"] for m in GIZA_STONES]
    byid["mokattam_limestone"]["notes"] = "The bedrock of Giza, the Sphinx included. No test split by rock layer (Member I, II, III) was found, so its figures are borrowed from the backing blocks of the three pyramids, cut from the same rock."
    byid["aswan_pink_granite"]["composition"][0]["conditions"] = "the source calls the sample only an \"unaffected granite surface\", and this much iron isn't normal for pink granite: not the make-up of the King's Chamber stone. Quoted there from a 1996 study"
    khufu = next(s for s in d["site_materials"] if s["wikidata"] == "Q37200")
    khufu["materials"].insert(0, {"material_id": "great_pyramid_backing_limestone", "role": "backing blocks behind the lost casing, tested", "share_percent": None, "share_note": None, "source": HEMEDA, "basis": "read"})
    used, stones = set(), []
    for m in d["materials"]:
        rows = []
        for i, p in enumerate(m["properties"]):
            if p["source"] in LEFT_OUT or p["source"] == "removed":
                continue
            used.add(p["source"])
            rows.append(tidy({"p": p["property"], "min": p["min"], "typ": p["typical"], "max": p["max"], "unit": p["unit"], "n": p["n"], "match": p["match"],
                              "cond": p["conditions"], "src": p["source"], "basis": p["basis"], "check": p.get("check"), "key": f"materials/{m['id']}/{p['property']}/{i}"}))
        comp = []
        for i, c in enumerate(m["composition"]):
            if c["source"] in LEFT_OUT:
                continue
            used.add(c["source"])
            comp.append(tidy({"kind": c["kind"], "values": c["values"], "n": c["n"], "cond": c["conditions"], "src": c["source"], "basis": c["basis"], "check": c.get("check"), "key": f"materials/{m['id']}/composition/{i}"}))
        aliases = [a for a in m["aliases"] if fold(a) not in TOO_WIDE] + MORE_NAMES.get(m["id"], [])
        stones.append(tidy({"id": m["id"], "name": NAMES.get(m["id"], m["name"].replace(" (class)", "")), "rock": m["rock_type"], "quarry": m["quarry"], "aliases": aliases, "rows": rows, "composition": comp,
                            "stand_ins": m["proxy_ids"], "note": m["notes"]}))
    sites = [tidy({"name": s["name"], "qid": s["wikidata"], "recorded": s.get("material_as_recorded"),
                   "stones": [tidy({"id": x["material_id"], "role": x["role"], "share": x["share_percent"], "note": x["share_note"], "source": x["source"], "basis": x["basis"]}) for x in s["materials"]],
                   "none": s["status"] if s["status"] != "listed" else None}) for s in d["site_materials"]]
    diffs = [differences_row(x, i, "materials", d["sources"]) for i, x in enumerate(d["differences"])]
    used |= {"wmohs"}
    return {"about": {"made": d["meta"]["created"], "units": {k: v for k, v in d["meta"]["units"].items()}, "mohs_minerals": d["meta"]["mohs_minerals"],
                      "match": "quarry: tested on stone from that quarry. monument: taken from the monument. formation: the same rock unit. other_quarry: a different place. generic: a general figure.",
                      "check": "ok: a second reader found the same figure in the source. corrected: the second reader fixed it. unconfirmed: not re-read yet."},
            "sources": {k: tidy({x: v.get(x) for x in ("title", "url", "doi", "year", "note")}) for k, v in d["sources"].items() if k in used and k not in LEFT_OUT},
            "stones": stones, "sites": sites, "differences": diffs}


# Records of one place are left out together when the model is tested on that place.
PLACES = {"petra": "Petra", "khmer": "Angkor", "ta_keo": "Angkor", "brittany": "Brittany churches", "kerlescan": "Carnac", "massif": "Massif Central", "western": "Western Wall", "giza": "Giza"}
# The catalogue names CC BY-SA in its table and CC BY 2.0 in its text. The stricter one is followed: docs/adr/ADR-011.
RAIN_LICENCE = "CC BY-SA. The catalogue also names CC BY 2.0 in its text; this project keeps to the stricter one."
SOFT = ["massif_soft_limestone", "western_wall_micrite", "giza_great_pyramid"]
TESTED_ON = {"western_wall_micrite": "Western Wall, eroded blocks", "amman_temple_mean": "Great Temple of Amman", "petra_theatre_horizontal": "Petra Roman Theatre, flat surfaces",
             "petra_theatre_vertical": "Petra Roman Theatre, upright surfaces", "ta_keo": "Ta Keo, Angkor", "kerlescan_basins": "Kerlescan menhirs, Carnac (basins)",
             "brittany_paris": "South Brittany churches", "sw_england_forts": "South-west England granite forts", "karnak_granite": "Karnak granite sanctuary", "alberuela": "Alberuela Castle",
             "el_morro": "El Morro inscriptions", "massif_soft_limestone": "soft limestone churches of the Massif Central"}
# The Great Pyramid isn't in the test: nobody measured a depth there, and its core has stood bare for about 1,000 years, not 4,700.
KHUFU_NOTE = ("Not used as a test. The review prints 200 mm per 1,000 years from a 1960 study that couldn't be opened; nobody measured a depth. The study's own summary says the casing came off only about "
              "1,000 years ago, so the core has been open about that long, and not since it was built.")


def erosion(folder: Path) -> dict:
    d = read(folder, "erosion.json")
    rates = []
    next(r for r in d["rates"] if r["id"] == "giza_great_pyramid").update(exposure_years=1000, note=KHUFU_NOTE)
    for r in d["rates"]:
        rates.append(tidy({"id": r["id"], "rock": r["material_class"], "stone": r["stone"], "structure": r["structure"], "location": r["location"], "process": r["process"],
                           "rain": r["climate"]["rain_mm_yr"], "temp": r["climate"]["mean_temp_c"], "exposure": r["exposure"], "years": r["exposure_years"],
                           "low": r["rate_mm_per_1000yr"]["low"], "high": r["rate_mm_per_1000yr"]["high"], "statistic": r["statistic"], "method": r["method"],
                           "source": tidy({"title": r["source"], "read_in": None if r["read_in"] in ("same", "abstract") else r["read_in"],
                                           "url": r["url"] or (f"https://doi.org/{r['doi']}" if r["doi"] else None)}),
                           "basis": r["basis"], "fit": r["used_to_fit_model"] or None, "place": next((v for k, v in PLACES.items() if r["id"].startswith(k)), None), "note": r["note"],
                           "tested_as": TESTED_ON.get(r["id"]), "check": r.get("check"), "key": f"erosion/{r['id']}"}))
    climates = []
    for c in d["climates"]:
        slices = [tidy({"from": s["from_year"], "to": s["to_year"], "low": s["rain_mm_low"], "typical": s["rain_mm_typical"], "high": s["rain_mm_high"], "basis": s["basis"], "source": s.get("source")})
                  for s in c["slices"]]
        climates.append(tidy({"id": re.sub(r"[^a-z]+", "-", fold(c["sample_point"]["site"])).strip("-"), "name": c["region"], "lat": c["sample_point"]["lat"], "lon": c["sample_point"]["lon"], "slices": slices,
                              "evidence": c.get("proxy_evidence"), "modern": (c.get("modern_check") or {}).get("observed"), "note": c.get("note")}))
    x = d["sphinx_example"]
    sphinx = {"id": "sphinx", "name": "Great Sphinx: the walls of its enclosure", "stone": "mokattam_limestone", "rate_class": "soft_limestone", "region": "giza", "process": "any", "end_year": 2026,
              "exposure": [{"from": e["from_year"], "to": e["to_year"], "low": e["low"], "high": e["high"]} for e in x["inputs"]["exposed_fraction"]],
              "exposure_note": x["inputs"]["exposed_fraction_sources"], "measured_note": "No published depth in mm was found for the walls or the body.",
              "starts": [{"year": -9700, "label": "Schoch, later estimate", "side": "alternative"}, {"year": -7000, "label": "Schoch, first estimate, older end", "side": "alternative"},
                         {"year": -5000, "label": "Schoch, first estimate, younger end", "side": "alternative"}, {"year": -2800, "label": "Reader, Early Dynastic", "side": "alternative"},
                         {"year": -2500, "label": "Khafre", "side": "mainstream"}],
              "seismic": x["seismic_check"], "can_settle": [], "cannot_settle": [], "would_help": x["what_would_help"]}
    why: dict[str, list] = {}
    for e in d["explanations"]:
        why.setdefault(e["difference_id"], []).append(e)
    diffs = [differences_row(q, i, "erosion", explanations=why.get(q["id"], [])) for i, q in enumerate(d["differences"])]
    f = d["model"]["rain_only_floor_for_carbonates"]
    return {"about": {"made": d["made"], "plain": d["model"]["plain"], "reference_rain_mm": 600, "limits": ["It gives the average loss of a flat face. Hollows, cracks and fallen slabs go much deeper.", "Rates change with time: gravestones in New South Wales went from 5 to 25 mm in 1,000 years after their first 110 years (Wells and others 2008).",
                                 "Soft layers in one rock can lose far more than hard ones: up to 100 times more at the Western Wall.", "Records of limestone in dry places are few. None was found for sarsen, moai tuff, Barabar granite or the stones of the Andes."],
                      "better_method": "A better test: compare the same layer of rock on a surface of known date nearby. At Giza that means dated Fourth Dynasty cuts in the Sphinx's own layer, buried for as long. The rate then cancels out, and most of the doubt with it.",
                      "class_notes": "Limestone and marble count as one kind; granite, andesite and basalt as another. Records of polluted air, sea spray, single years and whole landscapes are listed but left out of the sums.",
                      "burial": "Buried stone is taken to lose nothing. For: rain flutes on Carnac's menhirs stop at the old ground line (Lageat and others 1994). Against: James Harrell (1994) argues damp sand speeds the decay of clayey limestone. Set a share to try his case.",
                      "runoff": "Rain counts once unless you raise this. Colin Reader puts more than 1.5 km of slope above the Sphinx's west wall, so gathered water could be far more than the rain that fell there. Nobody has measured it.",
                      "rain_only": {"um_per_m": 18.8, "source": {"title": f["source"].split(",")[0] + ", quoted in Castillo-Miranda and others 2017, Atmosfera 30(3)", "url": "https://doi.org/10.20937/atm.2017.30.03.01"},
                                    "caution": "At St Paul's Cathedral the measured loss was about three times this sum."},
                      "climate_source": {"title": d["climate_source"]["cite"], "url": "https://doi.org/10.16904/envidat.211", "licence": RAIN_LICENCE}},
            "soft_limestone": {"records": SOFT, "log10_sd": 0.6, "note": "Three records only, so the spread was widened by hand. One is a review's figure for the Great Pyramid that rests on a 1960 study nobody could open here."},
            "rates": rates, "climates": climates, "presets": [sphinx], "differences": diffs}


# ---------------------------------------------------------------- sound, and what differs from part to part
# The researchers' place names -> the place they are shown under. A list means the entry is shown under each.
KHUFU, SPHINX = "Great Pyramid of Khufu", "Great Sphinx of Giza"
PLACE = {"Great Pyramid of Khufu, Giza": KHUFU, "Great Sphinx, Giza": SPHINX, "Giza plateau": SPHINX, "Great Sphinx of Giza and the Sphinx Temple": SPHINX,
         "Great Sphinx and Khafre Valley Temple, Giza": SPHINX, "Chavin de Huantar": "Chavín de Huántar", "Petra Roman Theatre": "Petra", "Kerlescan, Carnac": "Carnac", "Hagar Qim, Malta": "Ħaġar Qim",
         "Maltese temples": ["Ħaġar Qim", "Mnajdra"], "Maeshowe and Newgrange": ["Maeshowe", "Newgrange"], "Avebury, Tikal and others": "Avebury", "Stonehenge replica, Maryhill (USA)": "Stonehenge",
         "British and Irish chambers": ["Newgrange", "Wayland's Smithy", "Chun Quoit", "Carn Euny (fogou, beehive chamber)", "Loughcrew Cairn L", "Loughcrew Cairn I"],
         "Painted caves of northern Spain": ["La Garma cave", "Las Chimeneas cave", "La Pasiega cave", "El Castillo cave", "Tito Bustillo cave"], "Western Wall, Jerusalem": "Western Wall",
         "Gebel el-Silsila quarries (Luxor/Karnak stone)": "Gebel el-Silsila quarries", "Egyptian hard-stone vases and bowls": "Early Egyptian stone vessels",
         "Predynastic and Early Dynastic Egyptian stone vessels": "Early Egyptian stone vessels"}
# The atlas record each place belongs to, by Wikidata id.
ATLAS = {KHUFU: "Q37200", SPHINX: "Q130958", "Karnak": "Q1306397", "Osireion, Abydos": "Q2033435", "Loughcrew (Cairn T)": "Q202563", "Balnuaran of Clava Northeast": "Q39505213", "Carnac": "Q1739261",
         "Dolmen of Menga": "Q1143218", "Barnenez": "Q808456", "Boscawen-Un": "Q894360", "Pumapunku": "Q665223", "Teotihuacan": "Q29238", "Early Egyptian stone vessels": "Q133278579", "Stonehenge": "Q39671",
         "Newgrange": "Q339503", "Knowth": "Q1482124", "Maeshowe": "Q507076", "Avebury": "Q661855", "Göbekli Tepe": "Q214944", "Chavín de Huántar": "Q732554", "El Castillo, Chichén Itzá": "Q1128327",
         "Ħal Saflieni Hypogeum": "Q755514", "Ħaġar Qim": "Q343053", "Mnajdra": "Q584366", "Ġgantija": "Q216862", "Tarxien Temples": "Q1064331", "West Kennet Long Barrow": "Q541312",
         "Stones of Stenness": "Q1478558", "Ring of Brodgar": "Q643631", "Rollright Stones": "Q7361310", "Bryn Celli Ddu": "Q2519821"}
TIME_WORDS = {"open": "ends open", "with": "", "blankets": "with blankets", "mid": "middle notes", "mean": "mean", "min": "shortest", "max": "longest"}


def places_of(name: str) -> list[str]:
    p = PLACE.get(name, name)
    return p if isinstance(p, list) else [p]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(name.replace("Ħ", "H").replace("ħ", "h").replace("Ġ", "G").replace("ġ", "g"))).strip("-")


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def decay(v) -> dict | None:
    """Reverberation as either bands ({hz, rows}) or a list of [what, seconds]."""
    if v is None:
        return None
    if number(v):
        return {"list": [["Reverberation", v]]}
    if "octave_hz" in v:
        return {"hz": v["octave_hz"], "rows": {k: x for k, x in v.items() if k != "octave_hz"}}
    out = []
    for k, x in v.items():
        for k2, y in x.items() if isinstance(x, dict) else [(None, x)]:
            what = k.replace("_", " ") if k2 is None else f"{k2.replace('_', ' ').replace('open', 'ends open')}, direction {k[0]}"
            out.append([what, " to ".join(map(str, y)) if isinstance(y, list) else y])
    return {"list": out}


def cells(parts: list, values, tones: bool = False) -> list[dict]:
    """The values of a difference, one entry per part: {part, lo, hi} when it's a number or a range, {part, text} when it isn't.
    With `tones`, two numbers are two separate notes and not the ends of a range."""
    if not values:
        return []
    if isinstance(values, dict):
        rows = []
        for i, (k, v) in enumerate(values.items()):
            short = (len(k) <= 3 or k.isdigit()) and k != "all"
            rows.append(("All of them together" if k == "all" else parts[i] if short and i < len(parts) else k[:1].upper() + k[1:].replace("_", " "), v, None))
    elif isinstance(values[0], dict):
        rows = [(v["area"], v["value"], v.get("text")) for v in values]
    else:
        rows = list(zip(parts, values, [None] * len(values)))
    out = []
    for part, v, text in rows:
        r = re.fullmatch(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", v.strip()) if isinstance(v, str) else None
        if r:
            v = [float(r[1]), float(r[2])]
        if isinstance(v, list) and len(v) == 1:
            v = v[0]
        if tones and isinstance(v, list):
            out.append({"part": part, "text": " and ".join([", ".join(f"{x:g}" for x in v[:-1]), f"{v[-1]:g}"])})
        elif number(v):
            out.append(tidy({"part": part, "lo": v, "hi": v, "text": text}) | {"lo": v, "hi": v})
        elif isinstance(v, list) and len(v) == 2 and all(map(number, v)):
            out.append(tidy({"part": part, "text": text}) | {"lo": min(v), "hi": max(v)})
        else:
            out.append(tidy({"part": part, "text": text or (", ".join(map(str, v)) if isinstance(v, list) else v)}))
    return out


# A row the second reader found missing, read in Danley's own article.
ADDED = [{"id": "E148", "site": "Great Pyramid of Khufu, Giza", "part": "King's Chamber with its passages (resonator model)", "part_type": "chamber plus passage", "result_type": "calculated",
          "physical_quantity": "air_sound", "frequencies_hz": [2.5], "q_or_decay": None, "reverberation_s": None, "method": "Computer model of the chamber and passages as linked resonators; lowest tones start at about 2.5 Hz",
          "instrument": None, "positions": None, "n_points": None, "dimensions_m": None, "material": None, "who": "Tom Danley", "year": 2000, "basis": "read", "tests_disagree": None, "check": "ok",
          "source": {"title": "The Great Pyramid: Early Reflections & Ancient Echoes", "url": "https://www.prosoundweb.com/the-great-pyramid-early-reflections-ancient-echoes/"},
          "note": "Close to the 2.3 to 2.6 Hz at which the stone itself shakes there (ELGabry and others 2026), though one is air and the other is stone."}]


def sound(folder: Path, layers: dict[str, list], pool: list[dict]) -> dict:
    a, e = read(folder, "acoustics.json"), read(folder, "acoustics-egypt.json")
    for m in a["measurements"]:
        if m["site"] == "Kanheri Caves" and m["part"] in KANHERI:
            m.update(reverberation_s=KANHERI[m["part"]], check="corrected", notes="T10, T20 and T30 are three ways to time the same dying sound. The paper's table prints one value fewer in this row than it has columns; these are the last three.")
    places: dict[str, dict] = {}
    def at(name):
        return places.setdefault(name, {"id": slug(name), "name": name, "qid": ATLAS.get(name), "parts": {}, "untested": [], "differences": [], "recordings": []})
    rows = [(f"acoustics.json/measurements[{i}]", m, m["measured_calculated_claimed"], "air_sound", link(m["source"]), m.get("notes")) for i, m in enumerate(a["measurements"])]
    rows += [(f"acoustics-egypt.json/{m['id']}", m, m["result_type"], m["physical_quantity"], link(m["source"]), m["note"]) for m in [*e["results"], *ADDED]]
    for key, m, kind, quantity, source, note in rows:
        part = m["part"] if m["site"] != "Stonehenge replica, Maryhill (USA)" else f"Replica at Maryhill, USA: {m['part'].lower()}"
        q = m["q_or_decay"]
        speed = m.get("shear_wave_speed_m_s")
        by_app = str(m["who"] or "").startswith("app")
        r = tidy({"kind": kind, "of": quantity, "hz": None if speed else m["frequencies_hz"], "height": q.get("hvsr_amplitude") if isinstance(q, dict) else None,
                  "level_db": q.get("level_dB") if isinstance(q, dict) else None, "decay_note": q if isinstance(q, str) else None, "speed": speed, "decay": decay(m["reverberation_s"]),
                  "method": m["method"], "instrument": m["instrument"], "positions": ", ".join(m["positions"]) if isinstance(m["positions"], list) else m["positions"], "points": m.get("n_points"),
                  "stone": m["material"], "who": "This app's own sum" if by_app else m["who"], "by_app": by_app or None, "year": m["year"], "source": source,
                  "basis": m["basis"] if m["basis"] in ("read", "secondhand") else None, "disagree": m["tests_disagree"], "note": note, "caveat": m.get("caveat"), "check": m.get("check"), "key": key})
        for name in places_of(m["site"]):
            at(name)["parts"].setdefault(part, {"part": part, "type": m["part_type"], "results": []})["results"].append(r)
    for u, field in [(x, "parts") for x in a["untested_parts"]] + [(x, "untested_parts") for x in e["untested"]]:
        name = u.get("site") or u["monument"]
        for p in places_of(name):
            if name == "Great Sphinx and Khafre Valley Temple, Giza":  # only the first is at the Sphinx; the temple's halls are listed with Khafre's pyramid
                at(p)["untested"] += u[field][:1]
                at("Pyramid of Khafre, Giza")["untested"] += ["Valley Temple: " + x.replace("Side", "side") for x in u[field][1:]]
            else:
                at(p)["untested"] += u[field]
            if u.get("note") or u.get("search"):
                at(p).setdefault("search_note", u.get("note") or f"How it was looked for: {u['search']}.")
    for r in a["recordings"]:
        r["licence"] = {"Stonehenge 2200 BC (1:12 model)": "CC BY 4.0"}.get(r["site"], "Licence not stated: ask before reusing" if "not stated in the file folder" in str(r["licence"]) else r["licence"])
        r["site"] = r["site"].removesuffix(" 2200 BC (1:12 model)")
        for p in places_of(r["site"]):
            if p in places:
                places[p]["recordings"].append(tidy({k: r[k] for k in ("what", "url", "size", "licence", "access")}))
    # The first difference repeats the rooms' notes; take them from the rows, which carry the second reader's corrections.
    a["differences"][0]["quantity"] = "notes that fit each room's size (Hz)"
    next(x for x in e["differences"] if x["id"] == "D3")["values"]["Reid"] = "125 in 1996, later refined to 121"
    a["differences"][0]["values"] = {k: next(m["frequencies_hz"] for m in a["measurements"] if m["part"] == f"Chamber {k}") for k in a["differences"][0]["values"]}
    a["differences"][11].update(size_vs_error="Large gaps, all by the same measure (T20). One balloon and one microphone point per cave.", values={"1": 2.39, "3": 5.08, "11": 5.6})
    # Read again in the paper: the odds ratio is 0.462 for one step up on its scale for low notes, so 1 / 0.462 for one step down; p < 0.0005 is for the whole model, which explains 18.1%.
    a["differences"][10].update(size_vs_error="The link is real but weak. A result this clear would turn up by chance less than once in 2,000 tries, yet it explains only about 18% of where the dots and lines are.",
                                values={"Points with dots and lines": "about 2.2 times as likely for each step down on the paper's scale for low notes. A low score means some low notes may boom"})
    next(x for x in e["differences"] if x["id"] == "D7").update(
        parts=["Block NW9", "Block NW8", "Block NW10", "Block NW11"], quantity="how deep the echo from the back of the block lies", unit="m",
        values={"Block NW9": 0.70, "Block NW8": 1.55, "Block NW10": 2.72, "Block NW11": 2.72, "Second, fainter echo at NW9": "about 2.0 m; 2.7 m in some images"},
        difference="These are depths of echoes, not measured block sizes. NW9 also gives a fainter echo at about 2.0 m (2.7 m in some images), seen again in a follow-up. The authors find an inner boundary or cavity plausible but can't tell which, and warn that uneven granite can look similar.")
    for i, x in enumerate(a["differences"]):
        layers["sound"].append(differences_row(x, i, "sound"))
    for i, x in enumerate(e["differences"]):
        layers["sound"].append(differences_row({**x, "id": x["id"].lower()}, i, "sound"))
    for x in read(folder, "lidar.json")["differences"]:
        v = x["values"]
        layers["precision"].append(differences_row({**x, "parts": ["Vases shown by UnchartedX", "Petrie Museum jars"], "quantity": "how far the bore sits off centre", "unit": "mm", "same_method": True,
                                                    "values": {"Vases shown by UnchartedX": v["unchartedx_bore_offset_mm"], "Petrie Museum jars": v["petrie_bore_offset_mm"]},
                                                    "size_vs_error": "Far above the scanner's error: its reference balls read 2 to 8 micrometres oval. The five vases are also rounder: 14 micrometres in the middle, against 37 for good modern machined vessels and 180 for modern handmade ones.",
                                                    "notes": "Five vases in private hands against excavated jars. Two preprints; the author says one method was used for both."}, 0, "precision"))
    pool = [*pool, *({"url": (r.get("source") or {}).get("url"), "check": r.get("check", "unconfirmed"), "basis": r.get("basis", "read"), "numbers": numbers([r.get(k) for k in ("hz", "height", "level_db", "decay", "decay_note", "speed", "note")])}
                     for p in places.values() for x in p["parts"].values() for r in x["results"] if not r.get("by_app"))]
    for layer, found in layers.items():
        for d in found:
            d["layer"], d["cells"] = layer, cells(d.get("parts") or [], d.pop("values", None), d["id"] in ("d3", "sound-1", "sound-2", "sound-9"))
            basis, urls = d.pop("basis"), {s.get("url") for s in d.get("sources", [])}
            d["cells"] = [standing(c, urls, basis, pool) for c in d["cells"]]
            for p in places_of(d.pop("site")):
                at(p)["differences"].append(d)
    out = [tidy({**p, "parts": list(p["parts"].values()), "untested": list(dict.fromkeys(p["untested"]))}) for p in places.values()]
    return {"about": {"made": a["date"], "measured": a["method_note"]["measured_resonance"], "cymatic": a["method_note"]["cymatic_pattern"], "found": a["method_note"]["what_was_found"],
                      "vibration": "Stone shaking (ambient vibration) isn't sound in a room. Its frequency is what the structure sways at; its strength is a relative figure."},
            "places": sorted(out, key=lambda p: (-sum(len(x["results"]) for x in p.get("parts", [])), p["name"])),
            "claims_checked": [tidy({"claim": c["claim"], "finding": c["finding"], "source": link(c["source"])}) for c in e["claims_checked"]]}


# Licences and dates the second reader corrected.
NOT_OUT = (None, "not released yet: the project page says \"Coming Soon\"")
SCAN_FIXES = {"fsbm-tb92": ("CC BY-NC 4.0", None), "Caracol": NOT_OUT, "Ball Court": NOT_OUT, "Temple of the Jaguars": NOT_OUT, "Xtoloc": NOT_OUT, "UCXZWU": ("CC BY, with the X-Tek and Nikon credit the record asks for", None),
              "stone-vessel-metrology": ("Code MIT; text and results CC BY 4.0; the UnchartedX scans aren't included", None)}


def scans(folder: Path) -> dict:
    """Scans and models a person can open or download. Links only: nothing is copied into the app."""
    d, out = read(folder, "lidar.json"), {}
    for name, x in d["datasets"].items():
        for y in x["data"]:
            for part, (licence, note) in SCAN_FIXES.items():
                if part in y["title"] or part in y["url"]:
                    y["licence"], y["note"] = licence or y["licence"], note or y["note"]
            if y["title"].startswith("Sketchfab") and y["licence"]:
                y["note"] = f"the uploader chose this licence, and may not own the scan. {y['note']}"
        rows = [tidy({"title": y["title"], "url": y["url"], "type": y["type"], "resolution": y["resolution"], "format": y["format"], "size": y["size"], "licence": y["licence"],
                      "form": bool(y["account_or_form_needed"]), "note": y["note"]}) | {"form": bool(y["account_or_form_needed"])} for y in x["data"]]
        if rows:
            out[name] = rows
    return {"about": {"made": d["retrieved"], "airborne": "Airborne laser scans are good to about 5 to 15 cm. That shows banks, ditches and big stones, and is far too coarse to measure how stone has worn.",
                      "sketchfab": "Sketchfab asks for a free account to download. Models there usually don't record their scale, so don't measure from them."}, "scans": out}


def link(v, sources: dict | None = None) -> dict | None:
    """A source as {title, url}, from any of the forms the researchers used."""
    if not v:
        return None
    if isinstance(v, dict):
        if v.get("cite") and not v.get("url"):
            return link(v["cite"])
        return tidy({"title": v.get("title") or v.get("cite"), "url": v.get("url") or (f"https://doi.org/{v['doi']}" if v.get("doi") else None), "licence": v.get("licence"),
                     "who": v.get("who"), "year": v.get("year")}) or None
    v = str(v)
    if sources and v in sources:
        return tidy({"title": sources[v]["title"], "url": sources[v]["url"]})
    doi = re.search(r"\b10\.\d{4,}/[^\s,;)]+", v)
    if doi and "http" not in v:
        return tidy({"title": v.replace(doi[0], "").strip(" ,;()"), "url": f"https://doi.org/{doi[0]}"})
    url = re.search(r"https?://\S+", v)
    text = re.sub(r"\s*https?://\S+", "", v).strip(" ;,")
    return tidy({"title": text.strip("()") if text else None, "url": url.group(0).rstrip(").,;") if url else None})


# The researchers' shorthand for what was compared, in plain words: (words, unit).
PLAIN = {"MgO (wt%)": ("magnesium oxide in the stone, by weight", "%"), "porosity (%)": ("pores in the stone", "%"), "feldspar (%)": ("feldspar in the stone", "%"), "hardness (words only)": ("hardness, in words", None),
         "building stone (words and t)": ("building stone", None), "dry strength of the rock type (MPa)": ("crushing strength of the kind of rock", "MPa"), "P-wave speed along bedding (m/s)": ("speed of sound waves along the layers", "m/s"),
         "T60, ends open (s)": ("time for a sound to die away, ends open", "s"), "T60 (s)": ("time for a sound to die away", "s"), "T20 (s)": ("time for a sound to die away", "s"), "RT20 (s)": ("time for a sound to die away", "s"),
         "T20 decay (s)": ("time for a sound to die away, by pitch", "s"), "RT at 125 Hz (s)": ("time for a low note (125 Hz) to die away", "s"), "mid reverberation (s)": ("time for a middle note to die away", "s"),
         "relative vibration amplitude (HVSR)": ("how strongly the stone shakes", "times"), "main vibration frequency (HVSR)": ("the note the stone shakes at", "Hz"), "deep Helmholtz resonance (Hz)": ("the deep note of chamber and passage together", "Hz"),
         "loss at third harmonic of shell trumpet, 800-900 Hz region (dB)": ("loudness lost at a shell trumpet's upper note, 800 to 900 Hz", "dB"), "main resonance (Hz)": ("main resonance", "Hz"),
         "background low-frequency peaks (Hz)": ("low notes in the background sound", "Hz"), "notes that fit each room's size (Hz)": ("notes that fit each room's size, calculated", "Hz")}
UNITS = {"um per year": "micrometres a year", "mm per 1000 yr": "mm in 1,000 years", "ratio": "times"}


# Every explanation that names a person or a paper was read again in that source (26 December 2026). These said something else, said
# more or less than the source, or hung the app's own idea on a name. Key: the difference and the first words of the researcher's text.
WATSON = "https://www.monumental.uk.com/archaeoacoustics"
HOUDIN = "https://www.3ds.com/fileadmin/kheops/renaissance/pdf/34_clues_for_the_theory.pdf"
REWORDED = {
    ("d1", "Builders put knowledge"): {"text": "The shape of the gallery and chamber alone could gather and steady low vibration from the ground. The paper offers this to be tested, and claims nothing about what the builders meant."},
    ("d1", "The stacked relieving"): {"text": "Shaking drops in the relieving chambers. The paper's summary says their shape actively lowers how the pyramid answers an earthquake, and its discussion says this fits the idea that they ease the stress on the King's Chamber. The authors don't say the rooms were built against shaking."},
    ("d1", "Height: any tall"): {"by": "app", "test": "Record at many heights at the same time; readings taken one after another can't show how the whole body sways"},
    ("d1", "HVSR in a room"): {"by": "app", "text": "This kind of reading, taken in a room inside a building, also depends on floor contact, loose slabs and visitors"},
    ("d2", "The structure was matched"): {"text": "The pyramid (about 2.3 Hz) and the ground (about 0.6 Hz) shake at very different rates, which lowers the risk of one feeding the other. The authors call any planned match \"purely speculative\".", "predicts": "Little extra shaking in the pyramid when the ground moves at its own rate", "test": "Record small earthquakes inside and outside at the same time"},
    ("d3", "The room was made"): {"text": "The pyramid's dimensions were designed to strengthen any sound made inside, with no power needed. The tones roughly form an F-sharp chord over many octaves.", "by": "Tom Danley, who ran tests there"},
    ("d4", "The box was tuned"): {"text": "The box was tuned to the male voice, as part of a room made to bring on altered states of consciousness.", "by": "Aaron Hilbert 2026"},
    ("d4", "The singer supplies"): {"by": "app", "source": None},
    ("d5", "The granite room"): {"text": "The King's Chamber was designed to bring on altered states of consciousness, with sound and with granite whose quartz gives a small voltage when it vibrates."},
    ("d5", "Hard, polished"): {"by": "app"},
    ("d5", "Hand claps"): {"by": "Smith and Beibin 2026"},
    ("d6", "Natural spread"): {"text": "Blocks differ in weathering, fine cracks or make-up of the granite.", "by": "Maier et al. 2026"},
    ("d6", "Blocks came from"): {"by": "app", "looked": True},
    ("d7", "Hidden space"): {"text": "A second entrance in the north wall, with a room behind it leading to two antechambers. The room would have held the gear that shut the entrance. A 1986 gravity survey found an area of low density in that wall's lower north-west corner, where he puts it. He doesn't name block NW9, which is in the upper row.",
                             "by": "Jean-Pierre Houdin 2011", "source": HOUDIN, "predicts": "A large flat echo, and less mass behind that corner in gravity readings or muon scans (muons are particles from space that pass through stone)", "test": "Look at that corner in the muon scans ScanPyramids has already made", "tested": "The 1986 survey found low density there. No other test is on file."},
    ("d7", "A boundary or cavity"): {"text": "An inner boundary or a cavity, in the block or just behind it. They call this plausible, but say uneven granite can send back echoes that look the same.", "by": "Maier et al. 2026"},
    ("d8", "Sound was planned"): {"text": "The sound may have been planned, in a temple to a goddess of music. The authors call this a matter of debate and know of no ancient text about it.", "by": "Warusfel and Emerit 2021, as an open question"},
    ("d8", "Columns, openings"): {"by": "app"},
    ("d9", "Stones were chosen"): {"text": "Sound may have been a key reason for moving the stones: to be rung at Stonehenge, or for the magic of the ringing hills they came from."},
    ("d10", "Built-in stress"): {"by": "A Rutgers University test in the 1960s, as told on Wikipedia"},
    ("d11", "Different players"): {"text": "The lowest note is poorly centred, so Kirby and Hickmann each drew a different pitch from it. Hickmann blew a copy, not the original.", "by": "Jeremy Montagu"},
    ("d12", "Someone at the base"): {"text": "He couldn't tell whether the sound came from the base, the broken top or the people standing there.", "by": "Strabo, who heard it in 20 BC"},
    ("d12", "Roman repair"): {"text": "The Roman repair put new weight on top and the sound stopped.", "by": "Wikipedia; New Scientist ran it in 1984 (only its headline was seen)", "source": "https://en.wikipedia.org/wiki/Colossi_of_Memnon"},
    ("sound-2", "The room answers"): {"text": "The room's echo would have supported ritual chanting and altered states of mind: a male voice at 70 or 114 Hz sets off the whole complex.", "by": "Debertolis, Coimbra and Eneix 2015"},
    ("sound-3", "Made for long"): {"text": "For the people who made it, the sound must have had special meaning and ritual power.", "by": "Rupert Till 2017"},
    ("sound-4", "Tombs may have been"): {"text": "Sound too low to hear can bring pressure, dizziness or unease, and at Maeshowe it may have added to the experience. He thinks it was very likely unintended.", "by": "Aaron Watson", "source": WATSON, "predicts": "People report such feelings in tight tombs and not in leaky ones", "test": "Blind listening test at 2 Hz", "tested": None},
    ("sound-5", "Chosen on purpose"): {"by": "Paul Devereux, as Matthew Wright reports him"},
    ("sound-6", "Sound was part"): {"text": "Sound was part of ritual here. Her thesis takes what people sensed at the site to be central to its rites.", "by": "Miriam Kolar"},
    ("sound-7", "Alcoves pick out"): {"text": "The alcoves support the notes of voices and shell trumpets, which would help players in different alcoves keep together.", "by": "Abel and colleagues 2008"},
    ("sound-8", "Shape: the central"): {"by": "app"},
    ("sound-9", "Ground vibration"): {"text": "The pillar is probably the centre of a mechanism of vibration and magnetic fields that affect the brain, and they take it to be hollow. As no underground streams are known below the mound, they put the low hum down to rock rubbing along geological faults. They call the results preliminary.", "by": "Debertolis, Gull\u00e0 and Savolainen 2017"},
    ("sound-9", "Water or a hollow"): {"text": "Water or a hollow below. The paper itself says no underground streams are known there."},
    ("sound-10", "Missing and fallen"): {"by": "Cox, Fazenda and Greaney 2020"},
    ("sound-10", "Built as a sound"): {"text": "The finished circle suited loud rhythmic music, which may have helped draw people into a trance.", "by": "Rupert Till's project", "source": "https://www.bradshawfoundation.com/stonehenge/stonehenge_sounds/", "tested": "Speech was 4.3 dB louder inside the model circle."},
    ("sound-11", "Painters chose passages"): {"by": "app"},
    ("sound-11", "Painters marked"): {"by": "An idea tested by Fazenda and colleagues"},
    ("sound-12", "Prayer halls"): {"text": "The builders of early Buddhist prayer halls may have kept the curved wooden ribs under the vault on purpose, for what they do to sound. He offers this as a surmise about such halls in general, and doesn't claim the makers knew the theory of sound.", "by": "Oommen Thomas",
                                    "source": "https://otaa.architexturez.net/doc/az-cf-226237", "predicts": "Halls that keep their ribs carry recitation better than bare ones", "test": "Compare halls with and without ribs, by loudspeaker"},
    ("sound-13", "Spaces were shaped"): {"text": "Edzn\u00e1 was designed as a sound device as well as a stage: the Main Plaza for crowds, the Small Acropolis for speech and smaller rites.", "by": "Navas-Reascos, Zalaquett and colleagues"},
    ("sound-14", "The stairs were made"): {"by": "David Lubman, who calls it speculation"},
    ("sound-14", "Any long, even"): {"by": "David Lubman's sums; later wave models agree"},
    ("sound-15", "Seat rows filter"): {"text": "The rows of seats hold back sound below about 500 Hz and send the rest to the audience. The university's own account says the Greeks did this without knowing it.", "side": "physical", "by": "Declercq and Dekeyser 2007", "source": "https://www.eurekalert.org/news-releases/527674"},
    ("sound-16", "Different tuff"): {"by": "Aslan, Saher and Tozoglu"},
    ("sound-17", "Rockfall or changed"): {"text": "At Fontanet, late rockfalls closed the first entrance and dulled the differences in sound.", "by": "Reznikoff and Dauvois"},
    ("materials-1", "A deliberate choice"): {"text": "The builders knew their stone and chose it to suit the job. The first roof slab, which lies open to the weather, is a better cemented rock of broken pieces, used to keep the damp out.", "side": "mainstream", "by": "José Antonio Lozano Rodríguez and colleagues 2023", "source": "menga2023",
                                              "tested": "Their one tested sample of that kind of stone had the most pores of the four kinds, about 30%."},
    ("materials-7", "The quartz stone"): {"text": "The quartz stone may mark the direction of the sun as it moves south after All Souls.", "by": "Wikipedia, which names nobody"},
    ("precision-1", "The privately held"): {"text": "The finest vases are heirlooms: an earlier, technologically advanced culture made them, and the first Egyptians inherited them.", "by": "Ben van Kerkwyk (UnchartedX)", "source": "https://veronicasart.com/egyptian-stone-vases-high-precision-or-complete-delusion-research-proves-one-thing/"},
    ("precision-1", "Difference of date"): {"by": "C. J. Tyrie, who leaves it open"}, ("precision-1", "Restoration or modern"): {"by": "C. J. Tyrie, who leaves it open"},
    ("precision-1", "Selection: only"): {"by": "C. J. Tyrie, who leaves it open", "text": "The two groups were chosen in different ways, so they may not compare like with like."},
    ("carnac_basins_flutes", "Rain run-off"): {"text": "Rain cut the flutes after the stones were raised. Basins come in two ages: some are older than the monument and were tipped upright with the stone, others formed on top later."},
    ("sphinx_floor_seismic", "Clay-rich and reef"): {"text": "The slow layer may be a natural bed of old coral reef, more porous than the rock below, not weathered stone.", "by": "James Harrell"},
    ("sphinx_head_vs_body", "The head is cut"): {"by": "K. Lal Gauri, as Colin Reader reports him"},
    ("petra_aspect", "Morning sun"): {"text": "Faces differ in how far the sun swings their temperature, and also in wetting and drying.", "by": "Paradise 2002, as Waragai 2017 reports him"},
    ("petra_theatre", "Water and salt"): {"by": "app"},
    ("el_morro_aspect", "The shaded side"): {"by": "Meierding 1993, as Waragai 2017 reports him"},
    ("ta_keo_before_after", "Cutting the forest"): {"text": "Cutting the forest let in sun and monsoon rain. Daily swings in heat and damp grew about three times, so the stone swells and shrinks more."},
    ("hagar_qim_shelter", "Under the shelter"): {"text": "Salt may form crystals more often under the shelter as the damp in the air rises and falls. The authors say they can't be sure of the cause yet."},
}
# Ideas the researchers' list lacked, each read in its own source or marked as the app's.
MORE_REASONS = {
    "d2": [{"text": "The builders understood the ground and planned the pyramid to last through earthquakes. The paper's summary calls its figures compelling evidence of that; its discussion says design on purpose can't be shown by such readings alone.", "side": "alternative",
            "proposed_by": "ELGabry et al. 2026, in the paper's summary", "source": "https://europepmc.org/article/PMC/PMC13194686", "what_it_predicts": "Other pyramids on other ground also shake at a different rate from the soil", "how_to_test": "Same survey at Khafre, Menkaure, Red and Bent Pyramids", "tested": None}],
    "d3": [{"text": "The King's Chamber was a tuned machine. Each granite beam above it was shaped until it rang in harmony with the Earth and the pyramid. Resonators in the Grand Gallery turned the Earth's vibration into sound and fed that extra energy into the room, and the quartz in the shaking granite made electricity.", "side": "alternative",
            "proposed_by": "Christopher Dunn, The Giza Power Plant (1998)", "source": "https://www.gizapyramid.com/articles/dunn-giza-power-plant", "what_it_predicts": "Struck one by one, the beams ring at the same note or simple multiples of it, and the box rings with the room",
            "how_to_test": "Tap each beam with a small hammer and record its note", "tested": "Not yet. Dunn says he found no record of anyone measuring the beams' notes, and takes the tuning as an inference."}],
    "d4": [{"text": "The box was designed for a male voice. Its best range, 114 to 122 Hz, matches the pitch of a man's voice almost exactly, and people lying in it hum without being asked.", "side": "alternative", "proposed_by": "Andrew Collins and Rodney Hale 2019",
            "source": "https://www.ancient-origins.net/node/12179", "what_it_predicts": "The box answers in that band with a loudspeaker and no singer", "how_to_test": "Test with women, men and a loudspeaker", "tested": None}],
    "sound-4": [{"text": "The 2 Hz resonance recorded in Maeshowe is too low to hear, but it might act on the body in unusual ways and even alter states of mind.", "side": "alternative", "proposed_by": "Aaron Watson, on his Newgrange page", "source": "https://aaronwatson.co.uk/newgrange",
                 "what_it_predicts": "Breathing, pulse or mood shift while the tone is on, and not when it is off", "how_to_test": "Blind test at 2 Hz with body sensors", "tested": None}],
    "sound-10": [{"text": "It is improbable that sound was a main driver of the design. The sky and an awe-inspiring look were more likely to matter.", "side": "mainstream", "proposed_by": "Cox, Fazenda and Greaney 2020",
                  "source": "https://salford-repository.worktribe.com/OutputFile/1487860", "what_it_predicts": "Changes between building phases don't track the sound", "how_to_test": "Compare models of each phase", "tested": None}],
    "sound-15": [{"text": "Architects of old studied how the voice climbs and shaped the rising rows of seats to suit it. They used the rules of mathematicians and musicians, so that words from the stage would reach the audience clearer and sweeter. He writes of theatres in general and doesn't name Epidaurus.",
                  "side": "alternative", "proposed_by": "Vitruvius, On Architecture 5.3.8", "source": "https://cts.perseids.org/read/latinLit/phi1056/phi001/perseus-eng1/5.3.7-5.5.2",
                  "what_it_predicts": "Theatres built by those rules carry speech better than plain slopes of the same size", "how_to_test": "Compare row shapes of theatres by date, with the same loudspeaker test", "tested": None}],
}
USED: set = set()


# Kanheri, Table 5: the rows of Caves 1 and 11 have one value fewer because C80 "was evaluated only for chaitya" (Cave 3), so the last three are T10, T20 and T30.
KANHERI = {"Cave 1": {"T10": 2.632, "T20": 2.3943, "T30": 2.0235}, "Cave 11 (Darbar)": {"T10": 4.9117, "T20": 5.6048, "T30": 4.7698}}
BASIS = {"read": 0, "abstract": 1, "secondhand": 2}


def numbers(o) -> set:
    if isinstance(o, dict):
        return set().union(*map(numbers, o.values())) if o else set()
    if isinstance(o, (list, tuple)):
        return set().union(*map(numbers, o)) if o else set()
    return {float(o)} if number(o) else {float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", o.replace(",", ""))} if isinstance(o, str) else set()


def standing(cell: dict, urls: set, basis: str, pool: list[dict]) -> dict:
    """How far one tile's figures were checked: found among the rows of its own sources, or else not re-checked."""
    mine = [r for r in pool if r["url"] in urls]
    want = numbers([cell.get("lo"), cell.get("hi")] if cell.get("lo") is not None else re.sub(r"\b(?:1[89]|20)\d\d\b", "", cell.get("text") or ""))
    if want:
        near = lambda x, r: any(abs(x - y) <= 0.006 * max(abs(y), 1) for y in r["numbers"])  # noqa: E731
        hits = [[r for r in mine if near(x, r)] for x in want]
        mine = [max(h, key=lambda r: sum(near(x, r) for x in want)) for h in hits] if all(hits) else []
    check = max((r["check"] for r in mine), key=RANK.get, default="unconfirmed")
    return {**cell, "check": check, "basis": max([basis, *(r["basis"] for r in mine)], key=BASIS.get)}


def differences_row(x: dict, i: int, where: str, sources: dict | None = None, explanations: list | None = None) -> dict:
    did = x.get("id") or f"{where}-{i + 1}"
    ex = []
    for e in [*(explanations if explanations is not None else x["explanations"]), *MORE_REASONS.get(did, [])]:
        row = {"text": e["text"], "side": e["side"], "by": e["proposed_by"], "source": e["source"][0] if isinstance(e["source"], list) and e["source"] else e["source"] or None,
               "predicts": e["what_it_predicts"], "test": e["how_to_test"], "tested": e["tested"]}
        for key, change in REWORDED.items():
            if key[0] == did and e["text"].startswith(key[1]):
                row.update(change)
                USED.add(key)
        ex.append(tidy({**row, "source": link(row["source"], sources)}))
    order = {"alternative": 0, "mainstream": 1, "physical": 2}
    words, unit = PLAIN.get(x["quantity"], (x["quantity"], UNITS.get(x.get("unit") or x.get("units"), x.get("unit") or x.get("units"))))
    basis = max((("abstract" if s.get("basis") == "abstract read" else s.get("basis") or "read") for s in x["sources"] if isinstance(s, dict)), key=BASIS.get, default="read")
    if not x["sources"]:  # the researcher named the source on the explanation only
        x = {**x, "sources": [e["source"] for e in x["explanations"] if e["source"]][:1]}
    return tidy({"basis": basis, "id": did, "site": x["site"], "parts": x.get("parts") or x.get("compared") or x.get("areas"), "quantity": words, "values": x["values"],
                 "unit": unit, "size": x.get("difference") or x.get("size_vs_error") or x.get("difference_vs_error"), "same_method": x["same_method"], "flag": x.get("flag"),
                 "sources": [s for s in (link(s, sources) for s in x["sources"]) if s], "why": sorted(ex, key=lambda e: order[e["side"]]), "note": x.get("notes"),
                 "key": f"{where}/differences/{x.get('id') or i}"})


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    stone, worn = materials(a.folder), erosion(a.folder)
    pool = [{"url": stone["sources"][r["src"]].get("url"), "check": r.get("check", "unconfirmed"), "basis": r.get("basis", "read"), "numbers": numbers([r.get(k) for k in ("min", "typ", "max")])} for m in stone["stones"] for r in m.get("rows", [])]
    heard = sound(a.folder, {"sound": [], "stone": stone.pop("differences"), "wear": worn.pop("differences"), "precision": []}, pool)
    if left := REWORDED.keys() - USED:
        raise SystemExit(f"These corrections found no explanation to correct: {sorted(left)}")
    maps, seen, used = {"maps": physical_maps.draw(heard, read(a.folder, "acoustics.json")["chambers"])}, scans(a.folder), set()
    heard, maps, seen, stone, worn = (physical_words.plain(x, used) for x in (heard, maps, seen, stone, worn))
    if left := physical_words.unused(used):
        raise SystemExit("These texts are no longer in the data, so their plain wording has nothing to replace:\n" + "\n".join(left))
    for name, data in (("sound", heard), ("maps", maps), ("scans", seen), ("materials", stone), ("erosion", worn)):
        write(a.out / f"{name}.json", data)
    from app import erosion as model
    model.forget()
    worn["validation"] = model.validate()
    write(a.out / "erosion.json", worn)
    model.forget()
    worn["presets"][0].update(model.example_findings(worn["presets"][0]))  # worked out by the model itself, so the words can't fall behind the sums
    write(a.out / "erosion.json", worn)


if __name__ == "__main__":
    main()
