"""The app's own figures for what the five archaeology skills report: engineering, weathering, archaeometry, symbols, dossier."""
import json
import math
import re

import pytest

from app import skill_checks as sc
from app import skills


def _only(checks, kind):
    found = [c["result"] for c in checks if c["kind"] == kind]
    assert len(found) == 1, [c["kind"] for c in checks]
    return found[0]


def _has(issues, *words):
    return any(all(w in i for w in words) for i in issues)


def _well_formed(issues):
    for i in issues:
        assert isinstance(i, str) and i.endswith("."), i
        assert not re.search(r"[.;]\s+[A-Z][a-z]", i), f"more than one sentence: {i}"


def _walk(v):
    yield v
    if isinstance(v, dict):
        for x in v.values():
            yield from _walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk(x)


# ---------------------------------------------------------------- registry
def test_registry_and_phases():
    assert set(sc.SKILL_CHECKS) == {"megalithic-engineering-calculator", "geological-weathering-evaluator", "anomalous-archaeometry-analyzer",
                                    "universal-symbol-tracer", "archaeological-intelligence-orchestrator"}
    assert [p["n"] for p in sc.PHASES] == [1, 2, 3, 4, 5, 6, 7]
    assert all(set(p) == {"n", "title", "skill", "key"} for p in sc.PHASES)
    assert [p["key"] for p in sc.PHASES[:5]] == ["geological_baseline", "engineering_physics", "metrology_and_tooling", "archaeoastronomy",
                                                 "symbolic_and_textual_links"]
    assert sc.PHASES[0]["skill"] == "geological-weathering-evaluator" and sc.PHASES[3]["skill"] == "archaeoastronomy-verifier"
    assert sc.PHASES[5]["skill"] is None and sc.PHASES[6]["skill"] is None and sc.PHASES[6]["key"] == "dual_paradigm_scorecard"


# ---------------------------------------------------------------- 1. engineering
def test_70_tonne_block_on_wet_mud():
    issues = []
    payload, checks = sc.engineering({"blocks": [{"label": "King's Chamber beam", "mass_t": 70, "surface": "wet mud", "claimed_crew": 200,
                                                  "claimed_force_kn": 120, "contact_area_m2": 2.0, "granite_removed_cm3": 47000,
                                                  "claimed_copper_loss_kg": 5, "claimed_charcoal_kg": 2000}]}, issues)
    b = _only(checks, "engineering")["blocks"][0]
    c = b["computed"]
    assert b["inputs"]["mu"] == [0.15, 0.25] and b["inputs"]["incline_deg"] == 0 and "incline 0° (level ground)" in b["assumed"]
    assert c["force_n"] == pytest.approx([70000 * 9.81 * 0.15, 70000 * 9.81 * 0.25])  # 103,005 to 171,675 N
    assert c["crew"] == [516, 1145]  # ceil(103005 / 200), ceil(171675 / 150)
    assert c["contact_pressure_kpa"] == pytest.approx(343.35) and c["exceeds_wet_soil_threshold"] is True
    assert any("150 kPa wet-soil threshold" in f for f in b["flags"])
    cu = c["copper"]
    assert cu["copper_cm3"] == pytest.approx([10000, 47000 / 3.7], rel=1e-5)
    assert cu["copper_loss_kg"] == pytest.approx([89.6, 47000 / 3.7 * 8.96 / 1000], rel=1e-5)
    assert cu["charcoal_kg"] == pytest.approx([89.6 * 15, 47000 / 3.7 * 8.96 / 1000 * 20], rel=1e-5)
    # The claimed crew and copper are far outside; the claimed force (120 kN) and charcoal are inside.
    assert b["claimed"]["claimed_crew"]["status"] == "below" and b["claimed"]["claimed_crew"]["flagged"]
    assert b["claimed"]["claimed_force_kn"] == {**b["claimed"]["claimed_force_kn"], "claimed": 120000, "status": "within", "flagged": False}
    assert b["claimed"]["claimed_copper_loss_kg"]["flagged"] and not b["claimed"]["claimed_charcoal_kg"]["flagged"]
    assert _has(issues, "claimed_crew", "61% below", "516 to 1,145") and _has(issues, "claimed_copper_loss_kg", "below")
    assert not _has(issues, "claimed_force_kn") and not _has(issues, "charcoal") and len(issues) == 2
    assert payload["blocks"][0]["claimed_crew"] == 200 and payload["blocks"][0]["mass_t"] == 70
    _well_formed(issues)


def test_volume_material_incline_and_nesting():
    issues = []
    obj = {"engineering_physics": {"site": "Aswan", "blocks": [
        {"name": "Obelisk section", "volume_m3": 30, "material": "Aswan red granite", "incline_deg": 10, "surface": "wooden rollers",
         "pull_per_person_n": "180-220", "crew": "1000-1200"},
        {"label": "Mislabelled", "mass_t": 200, "volume_m3": 30, "material": "basalt"},
        {"label": "Sledge test", "mass_t": 10, "mu": 0.05, "surface": "dry sand"},
        {"label": "Pumapunku slab", "mass_kg": 85000, "material": "andesite", "altitude_m": 3850, "friction": "wet silt"},
        {"label": "Downhill", "mass_t": 20, "incline_deg": -20, "surface": "rollers"},
    ]}}
    payload, checks = sc.engineering(obj, issues)
    rows = {b["label"]: b for b in _only(checks, "engineering")["blocks"]}
    ob = rows["Obelisk section"]
    assert ob["inputs"]["density_g_cm3"] == 2.7 and ob["inputs"]["density_range_g_cm3"] == [2.6, 2.8]
    assert ob["computed"]["mass_t"] == pytest.approx(81) and ob["computed"]["mass_range_t"] == pytest.approx([78, 84])
    s, c = math.sin(math.radians(10)), math.cos(math.radians(10))
    f = [81000 * 9.81 * (s + 0.05 * c), 81000 * 9.81 * (s + 0.10 * c)]
    assert ob["computed"]["force_n"] == pytest.approx(f, rel=1e-5)
    assert ob["computed"]["crew"] == [math.ceil(f[0] / 220), math.ceil(f[1] / 180)]
    assert ob["claimed"]["crew"]["status"] == "within"
    # Mass that disagrees with volume × the skill's basalt density (2.9-3.1 g/cm3) is flagged.
    assert rows["Mislabelled"]["claimed"]["mass_t"]["flagged"] and _has(issues, "Mislabelled", "mass_t", "87 to 93 t")
    # A mu that doesn't fit the named surface is flagged against the skill's range for that surface.
    assert rows["Sledge test"]["inputs"]["mu"] == [0.05, 0.05] and _has(issues, "Sledge test", "mu", "dry sand", "0.35 to 0.5")
    pp = rows["Pumapunku slab"]
    assert pp["inputs"]["mu"] == [0.15, 0.25] and pp["computed"]["mass_t"] == 85 and any("derate" in f for f in pp["flags"])
    dh = rows["Downhill"]
    assert dh["computed"]["force_n"][0] == 0 and dh["computed"]["crew"][0] == 0 and any("slide on its own" in f for f in dh["flags"])
    assert payload["site"] == "Aswan" and len(payload["blocks"]) == 5
    _well_formed(issues)


def test_single_block_at_top_level_and_odd_blocks():
    issues = []
    _, checks = sc.engineering({"label": "Test block", "mass_kg": 5000, "mu": 0.4}, issues)
    b = _only(checks, "engineering")["blocks"][0]
    assert b["computed"]["force_n"] == pytest.approx([19620, 19620]) and b["computed"]["crew"] == [99, 131]

    issues = []
    _, checks = sc.engineering({"blocks": [None, "x", {"label": "no mass"}, {"label": "odd", "mass_t": "heavy", "mu": 3},
                                           {"label": "bare", "volume_m3": 4}, {"volume_m3": [1, 2, 3], "mass_t": float("nan")}]}, issues)
    rows = _only(checks, "engineering")["blocks"]
    assert [r["label"] for r in rows] == ["no mass", "odd", "bare", "Block 6"] and all(r["computed"]["force_n"] is None for r in rows)
    assert _has(issues, "entry 1 isn't an object") and _has(issues, "entry 2 isn't an object")
    assert _has(issues, "Block 6 volume_m3 (a list) isn't a usable volume") and _has(issues, "Block 6 mass_t 'nan'")
    assert _has(issues, "'no mass'", "no mass_t") and _has(issues, "'odd'", "mass_t 'heavy'") and _has(issues, "'odd'", "mu 3", "clamped")
    assert _has(issues, "'bare'", "no density_g_cm3 or known material") and _has(issues, "neither mu nor a surface")
    _well_formed(issues)

    issues = []
    payload, checks = sc.engineering({"notes": "Tonnage unknown."}, issues)
    assert checks == [] and payload == {"notes": "Tonnage unknown."} and _has(issues, "no blocks the app could recompute")


# ---------------------------------------------------------------- 2. weathering
def test_sphinx_like_dissolution_diffusion_and_vp():
    issues = []
    obj = {"geological_baseline": {
        "lithology": "Member II limestone",
        "dissolution": {"area_m2": 6000, "depth_m": 1.0, "coverage_factor": 0.5, "q_total_m3": 1.0e6, "dissolved_mass_kg": 6.5e6},
        "diffusion": {"z1_m": 1.2, "z2_m": 2.5, "t1_years": 4500, "t2_years": 7000},
        "vp_profiles": [{"label": "west floor", "vp_m_s": 1500}, {"label": "south floor", "vp_m_s": 2500}, {"label": "bedrock", "vp_km_s": 3.0}],
    }}
    payload, checks = sc.weathering(obj, issues)
    r = _only(checks, "weathering")
    dis = r["dissolution"]
    assert dis["void_volume_m3"] == 3000 and dis["dissolved_mass_kg"] == pytest.approx(6.75e6)
    assert dis["q_total_m3"] == pytest.approx([1.35e8, 2.25e8])
    assert dis["inputs"]["density_kg_m3"] == 2500 and dis["inputs"]["purity_fraction"] == 0.9 and dis["inputs"]["c_eff_kg_m3"] == [0.03, 0.05]
    assert any("2,500" in a for a in dis["assumed"])  # the default density is reported
    assert dis["claimed"]["q_total_m3"]["flagged"] and not dis["claimed"]["dissolved_mass_kg"]["flagged"]
    dif = r["diffusion"]
    assert dif["t2_years"] == pytest.approx(4500 * (2.5 / 1.2) ** 2, rel=1e-5)  # 19,531 years
    assert dif["inputs"]["d1"] == dif["inputs"]["d2"] and dif["claimed"]["t2_years"]["flagged"]
    assert [p["ratio_to_fastest"] for p in r["vp_profiles"]] == [0.5, 0.833, 1.0] and r["vp_profiles"][2]["vp_m_s"] == 3000
    assert _has(issues, "dissolution.q_total_m3", "below") and _has(issues, "diffusion.t2_years", "19,531 years")
    assert not _has(issues, "dissolved_mass_kg")
    assert payload["lithology"] == "Member II limestone" and payload["dissolution"]["area_m2"] == 6000
    _well_formed(issues)


def test_weathering_options_and_gaps():
    issues = []
    _, checks = sc.weathering({"dissolution": {"area": "6,000 m2", "depth": 1, "density_g_cm3": 2.3, "purity": "95%", "eta": 0.1,
                                               "c_eq": 0.4, "catchment_area_m2": 1e6},
                               "diffusion": {"z1_m": 1, "z2_m": 2, "d1": 2, "d2": 1, "t2_years": 8000}}, issues)
    r = _only(checks, "weathering")
    dis = r["dissolution"]
    mass = 6000 * 1 * 2300 * 0.95
    assert dis["dissolved_mass_kg"] == pytest.approx(mass) and dis["q_total_m3"] == pytest.approx([mass / 0.04, mass / 0.04])
    assert dis["runoff_depth_over_catchment_mm"] == pytest.approx([mass / 0.04 / 1e6 * 1000] * 2)
    assert r["diffusion"]["t2_over_t1"] == 8 and r["diffusion"]["implied_t1_years"] == 1000
    assert issues == []

    issues = []
    _, checks = sc.weathering({"dissolution": {"area_m2": 100}, "diffusion": {"z1_m": "deep"}, "vp_profiles": "fast"}, issues)
    assert checks == []
    assert _has(issues, "dissolution needs area_m2 and depth_m") and _has(issues, "diffusion needs z1_m and z2_m")
    assert _has(issues, "z1_m 'deep'") and _has(issues, "vp_profiles should be a list")
    issues = []
    assert sc.weathering({"lithology": "granite"}, issues)[1] == [] and _has(issues, "no dissolution, diffusion or vp_profiles")


# ---------------------------------------------------------------- 3. archaeometry
def test_phone_scanned_vase_with_sub_threshold_runout():
    issues = []
    payload, checks = sc.archaeometry({"artifact": "Predynastic diorite vase", "metrology": {
        "runout_mm": 0.02, "wall_thickness_variance_mm": "30 µm", "instrument": "iPhone 15 LiDAR scan (Polycam app)"}}, issues)
    m = _only(checks, "archaeometry")["metrology"]
    assert m["runout_mm"] == 0.02 and m["beyond_freehand_threshold"] is True and m["consumer_instrument"] is True
    assert m["wall_thickness_variance_mm"] == 0.03
    assert any("beyond the freehand threshold the skill names" in f for f in m["flags"])
    assert _has(issues, "metrology.instrument", "no calibration statement", "runout_mm")
    assert payload["metrology"]["runout_mm"] == 0.02 and payload["artifact"] == "Predynastic diorite vase"
    _well_formed(issues)

    issues = []
    _, checks = sc.archaeometry({"metrology": {"runout_um": 20, "instrument": "structured light app",
                                               "calibration": "Checked against a 25 mm gauge block"}}, issues)
    m = _only(checks, "archaeometry")["metrology"]
    assert m["runout_mm"] == 0.02 and m["calibrated"] is True and not _has(issues, "calibration statement")

    issues = []
    _, checks = sc.archaeometry({"metrology": {"runout_mm": 0.3, "instrument": "Zeiss CMM", "calibrated": True}}, issues)
    m = _only(checks, "archaeometry")["metrology"]
    assert m["beyond_freehand_threshold"] is False and m["flags"] == [] and not _has(issues, "instrument")

    issues = []
    sc.archaeometry({"metrology_and_tooling": {"runout_mm": 0.01, "concentricity": 0.005}}, issues)
    assert _has(issues, "runout_mm, concentricity", "no instrument")


def test_processes_and_hypothesis_matrix():
    issues = []
    _, checks = sc.archaeometry({
        "composition": [{"material": "aluminium"}, {"material": "cast iron"}, {"material": "tin bronze", "required_temp_c": 1000},
                        {"material": "copper", "required_temp_c": 600}, {"material": "gold"}, {"process": "electrolytic refining"},
                        {"material": "unknown alloy", "temperature_c": 1600}],
        "hypotheses": {"A": {"name": "Genuine ancient craftsmanship", "score": 0.6}, "B": 1.4}}, issues)
    r = _only(checks, "archaeometry")
    caps = {p["name"]: p["capability"] for p in r["processes"]}
    assert caps == {"aluminium": "modern", "cast iron": "blast furnace", "tin bronze": "documented", "copper": "documented", "gold": None,
                    "electrolytic refining": "modern", "unknown alloy": "modern"}
    assert r["exceeds_documented_capability"] == ["aluminium", "electrolytic refining", "unknown alloy"]
    assert r["needs_blast_furnace"] == ["cast iron"]
    assert _has(issues, "'copper'", "600 °C", "1,085 °C") and not _has(issues, "tin bronze")
    h = r["hypotheses"]
    assert h["A"] == {"present": True, "label": "Genuine ancient craftsmanship", "score": 0.6}
    assert h["B"]["score"] == 1.0 and h["C"]["present"] is False
    assert _has(issues, "hypotheses.B score 1.4", "clamped") and _has(issues, "hypotheses has no hypothesis C")
    _well_formed(issues)

    issues = []
    _, checks = sc.archaeometry({"hypothesis_matrix": [{"id": "A", "score": 0.5}, {"name": "Modern forgery", "score": 0.2},
                                                       {"label": "Lost lathe technology", "score": "0.3"}]}, issues)
    h = _only(checks, "archaeometry")["hypotheses"]
    assert {k: v["score"] for k, v in h.items()} == {"A": 0.5, "B": 0.3, "C": 0.2} and issues == []

    issues = []
    sc.archaeometry({"metrology": {"runout_mm": 1, "instrument": "CMM"}}, issues)
    assert _has(issues, "no hypothesis matrix")


# ---------------------------------------------------------------- 4. symbols
OCCURRENCES = [
    {"site": "Göbekli Tepe", "country": "Turkey", "date": "c. 9600 BC", "substrate": "limestone pillar", "qid": "Q3071"},
    {"site": "Naqada", "country": "Egypt", "dating": "3200-3000 B.C.E."},
    {"site": "Mohenjo-daro", "country": "Pakistan", "date": "2500 BCE"},
    {"site": "Chavín de Huántar", "country": "Peru", "date": "900 BC"},
    {"site": "Copán", "country": "Honduras", "date": "AD 600"},
    {"site": "Great Zimbabwe", "country": "Zimbabwe", "date": 1500},
    {"site": "Karahan Tepe", "country": "turkey", "date": "Late Neolithic"},
]


def test_symbol_trace_dates_span_countries_and_links():
    issues, asked = [], []

    def find_site(name, qid):
        asked.append((name, qid))
        return {"site_id": "S-GOBEKLI", "name": "Göbekli Tepe", "lat": 37.223, "lon": 38.922} if qid == "Q3071" else None

    payload, checks = sc.symbols({"symbol_id": "handbag-motif", "geometry": {"symmetry": "bilateral"}, "global_occurrences": OCCURRENCES,
                                  "earliest_known_datum": "12,000 BC", "dual_paradigm_analysis": {"orthodox": "Cognitive convergence."},
                                  "open_anomalies": "Why the same carrying-vessel shape on three continents?"}, issues, find_site=find_site)
    r = _only(checks, "symbols")
    years = {o["site"]: o["year"] for o in r["occurrences"]}
    assert years == {"Göbekli Tepe": -9599, "Naqada": -3199, "Mohenjo-daro": -2499, "Chavín de Huántar": -899, "Copán": 600,
                     "Great Zimbabwe": 1500, "Karahan Tepe": None}
    assert r["occurrences"][1]["year_to"] == -2999 and r["occurrences"][0]["year_label"] == "9600 BC"
    assert r["earliest"]["site"] == "Göbekli Tepe" and r["latest"] == {"site": "Great Zimbabwe", "year": 1500, "year_label": "AD 1500"}
    assert r["span_years"] == 11099 and r["dated"] == 6 and r["undated"] == 1
    assert r["countries"] == 6 and r["country_list"][0] == "Turkey"  # "turkey" counts once
    assert r["sites_matched"] == [{"site": "Göbekli Tepe", "site_id": "S-GOBEKLI"}] and "Naqada" in r["sites_unmatched"]
    assert r["occurrences"][0]["site_link"]["lat"] == 37.223 and ("Göbekli Tepe", "Q3071") in asked and len(asked) == 7
    assert r["earliest_known_datum"]["differs_by_years"] == 2400
    assert _has(issues, "earliest_known_datum", "Göbekli Tepe", "2,400 years") and _has(issues, "no alternative side")
    assert _has(issues, "1 of 7 occurrences has no date", "Late Neolithic") and len(issues) == 3
    assert payload["global_occurrences"][0]["qid"] == "Q3071" and payload["open_anomalies"] == [
        "Why the same carrying-vessel shape on three continents?"]
    assert payload["dual_paradigm_analysis"] == {"orthodox": "Cognitive convergence.", "alternative": None}
    _well_formed(issues)


def test_symbol_dates_formats_and_odd_input():
    issues = []
    _, checks = sc.symbols({"symbol_id": "spiral", "earliest_known_datum": {"date": "11,600 BP", "site": "Göbekli Tepe"},
                            "occurrences": ["Newgrange, Ireland, c. 3200 B.C.", {"site": "Göbekli Tepe", "date": "11,600 BP"},
                                            {"site": "Malta", "date": {"from": "3600 BC", "to": "2500 BC"}}],
                            "dual_paradigm": {"orthodox_model": {"summary": "Entoptic forms"}, "alternative_model": "Precessional cipher"}},
                           issues, find_site=lambda name, qid: 1 / 0)
    r = _only(checks, "symbols")
    assert [o["year"] for o in r["occurrences"]] == [-3199, 1950 - 11600, -3599]
    assert r["occurrences"][2]["year_to"] == -2499 and r["earliest_known_datum"]["differs_by_years"] == 0
    assert all(o["site_link"] is None for o in r["occurrences"]) and r["dual_paradigm"] == {"orthodox": True, "alternative": True}
    assert _has(issues, "site lookup failed", "ZeroDivisionError") and len(issues) == 1

    issues = []
    payload, checks = sc.symbols({"symbol_id": "x", "global_occurrences": [None, 5, {"date": ["?"]}, "AD"]}, issues)
    r = _only(checks, "symbols")
    assert r["dated"] == 0 and r["span_years"] is None and r["sites_matched"] is None
    assert _has(issues, "4 of 4 occurrences") and _has(issues, "has no orthodox side") and _has(issues, "has no alternative side")

    issues = []
    assert sc.symbols({"symbol_id": "lonely"}, issues)[1][0]["result"]["occurrences"] == []
    assert _has(issues, "global_occurrences is missing or empty")


# ---------------------------------------------------------------- 5. orchestrator
GIZA = {
    "site_or_artifact_id": "Giza plateau: Great Pyramid and Sphinx enclosure",
    "geological_baseline": {"lithology": "Mokattam Formation, Member II", "paleoclimate_epoch": "African Humid Period",
                            "dissolution": {"area_m2": 6000, "depth_m": 1.0, "coverage_factor": 0.5},
                            "vp_profiles": [{"label": "west floor", "vp_m_s": 1500}, {"label": "east floor", "vp_m_s": 2500}]},
    "engineering_physics": {"blocks": [{"label": "King's Chamber beam", "mass_t": 70, "material": "Aswan granite", "surface": "wetted mud",
                                        "haulers": 300}]},
    "metrology_and_tooling": {"runout_mm": 0.3, "instrument": "CMM", "calibrated": True, "kerf_width_mm": 2,
                              "tool_wear": {"granite_removed_cm3": 47000, "copper_loss_kg": 100}},
    "archaeoastronomy": {"target": {"name": "Great Pyramid", "lat": 29.9792}, "orthodox_date": "2560 BC", "alternative_date": "10500 BC",
                         "alignments": [{"label": "King's south shaft", "star": "Alnitak", "value": 45.0, "side": "south"}]},
    "symbolic_and_textual_links": {"symbol_id": "ankh", "global_occurrences": [{"site": "Abydos", "country": "Egypt", "date": "3100 BC"}],
                                   "textual_references": ["Pyramid Texts", "Manetho, Aegyptiaca"]},
    "dual_paradigm_scorecard": {"orthodox_model": {"hypothesis": "Fourth Dynasty construction", "mechanism": "Ramps and sledges",
                                                   "feasibility_score": 0.8},
                                "alternative_model": {"hypothesis": "Older weathered substrate", "feasibility_score": 1.3}},
    "key_anomalies": ["Sphinx enclosure weathering depth", "Shaft alignments at two epochs"],
}


def test_orchestrator_runs_every_phase_and_the_scorecard():
    issues, sky_calls = [], []

    def sky_check(section, iss):
        sky_calls.append(section)
        return [{"kind": "alignment", "result": {"rows": []}}, "junk"]

    payload, checks = sc.orchestrator(GIZA, issues, sky_check=sky_check)
    assert [c["kind"] for c in checks] == ["dossier", "weathering", "engineering", "archaeometry", "alignment", "symbols", "scorecard"]
    assert sky_calls == [GIZA["archaeoastronomy"]]
    d = _only(checks, "dossier")
    assert d["present"] == [1, 2, 3, 4, 5, 6, 7] and d["missing"] == [] and all(p["present"] for p in d["phases"])
    assert d["scores"] == {"orthodox": 0.8, "alternative": 1.0} and d["key_anomalies"] == 2
    assert d["sub_checks"] == ["weathering", "engineering", "archaeometry", "alignment", "symbols"]
    assert _only(checks, "weathering")["dissolution"]["q_total_m3"] == pytest.approx([1.35e8, 2.25e8])
    eng = _only(checks, "engineering")["blocks"][0]
    assert eng["computed"]["crew"] == [516, 1145] and eng["claimed"]["haulers"]["flagged"]
    am = _only(checks, "archaeometry")
    assert am["metrology"]["beyond_freehand_threshold"] is False and am["hypotheses"] is None  # the matrix lives in the scorecard
    assert am["tool_wear"]["copper_loss_kg"] == pytest.approx([89.6, 113.816], rel=1e-5) and not am["tool_wear"]["claimed"]["copper_loss_kg"]["flagged"]
    assert _only(checks, "symbols")["earliest"]["year_label"] == "3100 BC"
    card = _only(checks, "scorecard")
    assert card["orthodox"]["feasibility_score"] == 0.8 and card["alternative"]["feasibility_score"] == 1.0
    assert card["orthodox"]["fields_missing"] == ["supporting_evidence", "unresolved_paradoxes"]
    assert _has(issues, "dual_paradigm_scorecard.alternative_model.feasibility_score 1.3", "clamped to 1")
    assert _has(issues, "engineering_physics block", "haulers 300")
    assert not _has(issues, "hypothesis matrix") and not _has(issues, "dual_paradigm_analysis") and len(issues) == 2
    assert payload["site_or_artifact_id"].startswith("Giza") and payload["phases_present"] == [1, 2, 3, 4, 5, 6, 7]
    assert payload["metrology_and_tooling"]["kerf_width_mm"] == 2 and "tool_wear" not in payload["metrology_and_tooling"]["metrology"]
    assert payload["dual_paradigm_scorecard"]["alternative_model"]["feasibility_score"] == 1.0
    assert payload["symbolic_and_textual_links"]["textual_references"][0] == "Pyramid Texts"
    _well_formed(issues)


def test_orchestrator_with_the_apps_sky_engine():
    issues = []
    _, checks = sc.orchestrator(GIZA, issues, sky_check=skills.archaeo_checks)
    row = _only(checks, "alignment")["rows"][0]
    assert row["star"] == "Alnitak" and [a["year_label"] for a in row["at_years"]] == ["2560 BC", "10500 BC"]


def test_orchestrator_missing_phase_one_and_scorecard():
    issues = []
    payload, checks = sc.orchestrator({"site_or_artifact_id": "Gunung Padang",
                                       "archaeoastronomy": {"notes": "Terrace axis toward Gede volcano"},
                                       "symbolic_and_textual_links": {"glyphs": ["incised andesite columns"]}}, issues,
                                      sky_check=lambda s, i: (_ for _ in ()).throw(RuntimeError("no target")))
    d = _only(checks, "dossier")
    assert d["present"] == [4, 5] and d["missing"] == [1, 2, 3, 6, 7] and d["scores"] == {"orthodox": None, "alternative": None}
    assert [c["kind"] for c in checks] == ["dossier", "scorecard"]
    assert _has(issues, "geological_baseline (phase 1) is missing", "false correlations")
    assert _has(issues, "phase 2 (engineering_physics)", "phase 6 (textual references") and not _has(issues, "phase 1 (")
    assert _has(issues, "dual_paradigm_scorecard (phase 7) is missing") and _has(issues, "sky check couldn't run", "RuntimeError")
    assert payload["symbolic_and_textual_links"] == {"glyphs": ["incised andesite columns"]}
    _well_formed(issues)


def test_orchestrator_lenient_shapes():
    issues = []
    _, checks = sc.orchestrator({"dossier": {"site_id": "Baalbek", "geology": "Limestone quarry beds", "engineering": {
        "stones": [{"label": "Stone of the Pregnant Woman", "mass_t": 1000, "surface": "rollers"}]},
        "scorecard": {"orthodox_model": "0.7", "alternative_model": "65%"}}}, issues)
    d = _only(checks, "dossier")
    assert d["site_or_artifact_id"] == "Baalbek" and d["scores"] == {"orthodox": 0.7, "alternative": 0.65}
    assert d["present"] == [1, 2, 7] and _only(checks, "engineering")["blocks"][0]["computed"]["crew"] == [
        math.ceil(1000e3 * 9.81 * 0.05 / 200), math.ceil(1000e3 * 9.81 * 0.10 / 150)]
    assert _has(issues, "geological_baseline is text rather than an object")

    issues = []
    _, checks = sc.orchestrator({"site_or_artifact_id": "X", "dual_paradigm_scorecard": {
        "orthodox_model": {"hypothesis": "Local"}, "alternative_model": {"feasibility_score": "high"}}}, issues)
    card = _only(checks, "scorecard")
    assert card["orthodox"]["feasibility_score"] is None and card["alternative"]["feasibility_score"] is None
    assert _has(issues, "orthodox_model has no feasibility_score") and _has(issues, "feasibility_score 'high' isn't a number")


# ---------------------------------------------------------------- never raise, always bounded
ODD = [
    None, [], "text", 42, {}, {"blocks": "three big ones"}, {"blocks": [1, None, [], {}]}, {"engineering_physics": [1, 2]},
    {"geological_baseline": "limestone"}, {"dissolution": {"area_m2": float("nan"), "depth_m": float("inf")}},
    {"mass_t": 1e300, "mu": -5, "incline_deg": 400}, {"mass_t": True, "volume_m3": [1, 2, 3]}, {"mass_t": "0", "contact_area_m2": 0},
    {"global_occurrences": [{"date": {"from": "x"}}, 5, None, "AD"], "earliest_known_datum": {"a": 1}},
    {"metrology": {"runout_mm": "-1", "instrument": ["CMM"]}}, {"composition": {"Cu": 85, "Sn": 12}}, {"composition": 7},
    {"hypotheses": "A only"}, {"hypotheses": {"A": None, "B": [], "C": {"score": "n/a"}}},
    {"dual_paradigm_scorecard": {"orthodox_model": [], "alternative_model": {"feasibility_score": "high"}}},
    {"symbolic_and_textual_links": [1, 2]}, {"key_anomalies": {"a": 1}}, {"site_or_artifact_id": {"name": None}},
    {"vp_profiles": {"west": "fast", "east": -3}}, {"diffusion": {"z1_m": 0, "z2_m": 1, "t1_years": -5}},
    {"symbols": [{"global_occurrences": "everywhere"}, "x"]}, {"dossier": "a string"},
    {"archaeoastronomy": ["a"], "metrology_and_tooling": "precise"},
    {"Mass (t)": "70 t", "Surface": "wet silt", "Incline (°)": "5"},
]


def _deep(n):
    d = {"blocks": "x"}
    for _ in range(n):
        d = {"engineering_physics": d, "x": [d]}
    return d


@pytest.mark.parametrize("name", sorted(sc.SKILL_CHECKS))
@pytest.mark.parametrize("obj", ODD + [_deep(30)], ids=lambda o: type(o).__name__)
def test_odd_input_never_raises(name, obj):
    issues = []
    fn = sc.SKILL_CHECKS[name]
    extra = {"find_site": lambda n, q: {"site_id": None}} if name in ("universal-symbol-tracer",) else {}
    payload, checks = fn(obj, issues, **extra)
    assert isinstance(payload, dict) and isinstance(checks, list)
    assert all(set(c) == {"kind", "result"} for c in checks)
    assert not _has(issues, "couldn't finish checking"), issues
    json.dumps([payload, checks], allow_nan=False)
    _well_formed(issues)


def test_lists_and_strings_are_bounded():
    issues = []
    long = "x" * 10000
    payload, checks = sc.engineering({"blocks": [{"label": long, "mass_t": 10, "mu": 0.1, "note": long}] * 200, "remarks": [long] * 500}, issues)
    assert len(payload["blocks"]) == 50 and len(_only(checks, "engineering")["blocks"]) == 50
    assert _has(issues, "blocks has 200 entries", "first 50")
    assert len(payload["blocks"][0]["label"]) == 200 and len(payload["blocks"][0]["note"]) == 2000 and len(payload["remarks"]) == 50
    for v in _walk([payload, checks]):
        assert not isinstance(v, list) or len(v) <= 50
        assert not isinstance(v, str) or len(v) <= 2000

    issues = []
    payload, checks = sc.symbols({"symbol_id": "s", "global_occurrences": [{"site": f"Site {i}", "date": f"{1000 + i} BC"} for i in range(80)]},
                                 issues)
    assert len(payload["global_occurrences"]) == 50 and _only(checks, "symbols")["dated"] == 50
    assert _has(issues, "global_occurrences has 80 entries")


def test_symbol_rows_keep_substrate_and_context():
    issues = []
    _, checks = sc.symbols({"symbol_id": "spiral", "global_occurrences": [
        {"site": "Newgrange", "date": "3200 BC", "substrate": "kerbstone", "context": "entrance stone"}]}, issues)
    row = checks[0]["result"]["occurrences"][0]
    assert row["substrate"] == "kerbstone" and row["context"] == "entrance stone"
