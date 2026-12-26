"""Audit fixes for what skills file: bad values are cleaned and explained, units and dates are read as written."""
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from app import skill_checks as sc
from app import skills
from app.models import Analysis
from tests.test_api import _client

ROOT = Path(__file__).resolve().parents[2]
E, W, A, S, O, V, M, D = ("megalithic-engineering-calculator", "geological-weathering-evaluator", "anomalous-archaeometry-analyzer",
                          "universal-symbol-tracer", "archaeological-intelligence-orchestrator", "archaeoastronomy-verifier",
                          "memetic-epidemiologist", "esoteric-truth-decoder")
F = "```"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with _client(tmp_path_factory.mktemp("skills")) as c:
        yield c


def fenced(raw: str) -> str:
    return f"Report\n{F}json\n{raw}\n{F}"


def file(c, skill, raw, **extra):
    raw = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    return c.post("/api/analyses", json={"skill": skill, "text": fenced(raw), **extra})


def has(issues, *words):
    return any(all(w in i for w in words) for i in issues)


def sky_json(value="45.0", extra="", lat="29.98"):
    return ('{"target":{"name":"G","lat":%s},"orthodox_date":"2560 BC","alternative_date":"10500 BC"%s,'
            '"alignments":[{"star":"Alnitak","value":%s,"side":"south"}]}' % (lat, extra, value))


# ---------------------------------------------------------------- SC-1, SEC-2, API-2: values that can't be stored or sent
@pytest.mark.parametrize("skill, raw", [
    (V, '{"target":{"lat":29.98},"numbers":[{"name":"x","value":NaN}]}'),
    (D, '{"nodes":[{"id":"a"}],"edges":[],"lenses":{"a":Infinity}}'),
    (M, '{"original_isolate":NaN,"transmission_vectors":[{"date":NaN}],"modern_presentation":"m","inoculation_strategy":"i"}'),
    (D, '{"nodes":[{"id":"a","label":"x\\ud800"}],"edges":[]}'),
    (E, '{"blocks":[{"label":"\\ud800","mass_t":5,"mu":0.3}]}'),
    (S, '{"symbol_id":"s","global_occurrences":[{"site":"\\udfff","date":"600"}]}'),
])
def test_unstorable_values_are_cleaned_and_reported(client, skill, raw):
    r = file(client, skill, raw, claim_id="CLM-SPHINX-001", site_id="SITE-Q37200")
    assert r.status_code == 201, r.text
    assert has(r.json()["issues"], "cleaned") or has(r.json()["issues"], "left blank")
    for path in ("/api/skills", "/api/analyses", "/api/sites/SITE-Q37200", "/api/claims/CLM-SPHINX-001", "/api/graph.json"):
        assert client.get(path).status_code == 200, path


def test_payload_sent_directly_is_cleaned(client):
    body = '{"skill":"%s","title":"t","payload":{"target":{"lat":30},"numbers":[{"value":NaN,"n\\ud800":"\\ud800"}]}}' % V
    r = client.post("/api/analyses", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 201 and r.json()["payload"]["numbers"][0] == {"value": None, "n\ufffd": "\ufffd"}


def test_rows_already_poisoned_load_again():
    rows = [Analysis(skill=V, claim_id="CLM-SPHINX-001", site_id="SITE-Q37200", title="old", report="r",
                     payload={"numbers": [{"value": float("nan"), "name": "kept"}]}, engine_checks=[{"x": float("inf")}], issues=["a\ud800"]),
            Analysis(skill=D, claim_id="CLM-SPHINX-001", title="old", report="r",
                     payload={"threat_level": 1, "graph": {"nodes": [{"id": "n\ud800", "label": "L\ud800"}], "edges": []}},
                     engine_checks=[], issues=[])]
    assert skills.to_dict(rows[0])["payload"] == {"numbers": [{"value": None, "name": "kept"}]}
    assert skills.to_dict(rows[0])["engine_checks"] == [{"x": None}]
    json.dumps([skills.to_dict(a) for a in rows], allow_nan=False, ensure_ascii=False).encode("utf-8")


def test_poisoned_decoder_row_doesnt_break_the_graph(session):
    session.add(Analysis(skill=D, claim_id="CLM-SPHINX-001", title="old", report="r", engine_checks=[], issues=[],
                         payload={"graph": {"nodes": [{"id": "n", "label": "L\ud800", "weight": float("nan")}], "edges": []}}))
    session.commit()
    json.dumps(skills.graph_json(session), allow_nan=False, ensure_ascii=False).encode("utf-8")
    listed = skills.list_analyses(session, claim_id="CLM-SPHINX-001")
    json.dumps(listed, allow_nan=False, ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------- SC-2: ordinary bad values
@pytest.mark.parametrize("skill, raw", [
    (V, sky_json('"about 45"')), (V, sky_json("null")), (V, sky_json("NaN")), (V, sky_json("[1]")),
    (V, sky_json(extra=',"tolerance":"loose"')), (V, sky_json(extra=',"tolerance":null')), (V, sky_json(lat="NaN")), (V, sky_json(lat="200")),
    (E, '{"report":{"a":1},"blocks":[{"mass_t":5,"mu":0.3}]}'), (E, '{"report":5,"blocks":[{"mass_t":5,"mu":0.3}]}'), (S, '{"report":["a"]}'),
    (D, '{"nodes":[{"id":"a","weight":1e999}],"edges":[]}'), (D, '{"threat_level":Infinity,"nodes":[{"id":"a"}],"edges":[]}'),
    (E, '{"blocks":[{"mass_t":' + "9" * 5000 + "}]}"), (E, '{"a":' + "[" * 50000 + "]" * 10 + "}"),
    (D, '{"nodes":[{"id":"a"}],"edges":[],"lenses":' + "[" * 900 + "]" * 900 + "}"),
], ids=lambda v: str(v)[:60])
def test_bad_values_never_give_a_500(client, skill, raw):
    r = file(client, skill, raw)
    assert r.status_code == 201, r.text[:300]
    assert client.get(f"/api/analyses/{r.json()['id']}").status_code == 200


def test_angles_written_with_a_degree_sign_are_read():
    for text in ("45°", "45 deg", "45 degrees", "45"):
        issues = []
        (check,) = skills.archaeo_checks(json.loads(sky_json(json.dumps(text), ',"tolerance":"1 deg"')), issues)
        assert check["result"]["rows"][0]["value"] == 45 and check["result"]["tolerance"] == 1 and issues == [], text


def test_only_the_unreadable_alignment_is_skipped():
    issues, obj = [], json.loads(sky_json())
    obj["alignments"].append({"star": "Sirius", "label": "bad one", "value": None})
    (check,) = skills.archaeo_checks(obj, issues)
    assert len(check["result"]["rows"]) == 1 and has(issues, "bad one", "skipped")


def test_a_report_that_isnt_text_is_kept_in_the_payload():
    report, payload, _, issues = skills.normalise(E, fenced('{"report":{"a":1},"blocks":[{"mass_t":5,"mu":0.3}]}'), None)
    assert report == "Report" and payload["report"] == {"a": 1} and has(issues, "report")


# ---------------------------------------------------------------- SC-3: finding the right JSON
def found(text, skill=E):
    issues = []
    report, obj = skills.split_report(text, issues, skill)
    return report, obj, issues


def test_a_fenced_list_of_blocks_is_kept_whole():
    _, obj, _ = found(fenced(json.dumps([{"label": f"b{i}", "mass_t": i + 1} for i in range(12)])))
    assert [b["label"] for b in obj["blocks"]] == [f"b{i}" for i in range(12)]
    _, obj, _ = found(fenced('[{"site":"Giza","date":"2560 BC"},{"site":"Uruk","date":"3200 BC"}]'), S)
    assert len(obj["global_occurrences"]) == 2


@pytest.mark.parametrize("real", ['{“blocks”:[{“label”:“REAL”,“mass_t”:800}]}', '{"blocks":[{"label":"REAL","mass_t":800,},]}'])
def test_smart_quotes_and_trailing_commas_are_repaired(real):
    text = f'Example\n{F}json\n{{"blocks":[{{"label":"EX","mass_t":1}}]}}\n{F}\nResult\n{F}json\n{real}\n{F}'
    _, obj, issues = found(text)
    assert obj["blocks"][0] == {"label": "REAL", "mass_t": 800} and has(issues, "repaired")
    assert found("Result: " + real)[1]["blocks"][0]["label"] == "REAL"


def test_repair_leaves_text_inside_strings_alone():
    _, obj, _ = found(fenced('{"blocks":[{"label":"a, ] b, }","mass_t":1},]}'))
    assert obj["blocks"][0]["label"] == "a, ] b, }"


def test_an_unreadable_last_block_is_reported():
    text = f'{F}json\n{{"blocks":[{{"label":"EX","mass_t":1}}]}}\n{F}\n{F}json\n{{"blocks":[{{"label":"REAL" "mass_t":800}}]}}\n{F}'
    _, obj, issues = found(text)
    assert obj["blocks"][0]["label"] == "EX" and has(issues, "couldn't be read", "earlier")
    _, obj, issues = found(fenced('{"blocks":[{"label":"REAL" "mass_t":800}]}'))
    assert obj is None and has(issues, "couldn't be read")


def test_a_truncated_block_isnt_replaced_by_its_last_inner_object():
    _, obj, issues = found(f'Report\n{F}json\n{{"blocks":[{{"label":"b0","mass_t":1}},{{"label":"b1","mass_t":2}}')
    assert obj is None and has(issues, "couldn't be read")


def test_a_filing_body_isnt_the_result():
    body = '{"skill":"megalithic-engineering-calculator","site_id":"SITE-Q37200","produced_by":"m"}'
    _, obj, issues = found(f'{F}json\n{{"blocks":[{{"mass_t":800}}]}}\n{F}\nFile with:\n{F}json\n{body}\n{F}')
    assert obj == {"blocks": [{"mass_t": 800}]} and issues == []
    assert found(fenced('{"skill":"x","payload":{"blocks":[{"mass_t":3}]}}'))[1] == {"blocks": [{"mass_t": 3}]}


def test_separate_sections_are_joined():
    text = f'{F}json\n{{"dissolution":{{"area_m2":1}}}}\n{F}\nand\n{F}json\n{{"diffusion":{{"z1_m":1}}}}\n{F}'
    _, obj, issues = found(text, W)
    assert obj == {"dissolution": {"area_m2": 1}, "diffusion": {"z1_m": 1}} and has(issues, "joined")
    assert found(text.replace("diffusion", "dissolution"), W)[1] == {"dissolution": {"z1_m": 1}}  # the last version wins


@pytest.mark.parametrize("text", [
    '{"blocks":[{"label":"a { b","mass_t":1},{"mass_t":2}]}', '{"blocks":[{"label":"a } b","mass_t":1},{"mass_t":2}]}',
    'Findings {in brief}. {"blocks":[{"mass_t":1},{"mass_t":2}]}\nDone :} ok {all}.',
    f'{F}json\n{{"n":"use {F}x{F} now","blocks":[{{"mass_t":1}},{{"mass_t":2}}]}}\n{F}',
    f'{F}python\nx = 1\n{F}\nThen\n{F}json\n{{"blocks":[{{"mass_t":1}},{{"mass_t":2}}]}}\n{F}',
    f'{F}Jsonc\r\n{{"blocks":[{{"mass_t":1}},{{"mass_t":2}}]}}\r\n{F}',
])
def test_json_is_found_among_braces_and_fences(text):
    _, obj, _ = found(text)
    assert obj and len(obj["blocks"]) == 2


@pytest.mark.parametrize("text", ['{"a":' * 20000, "{" * 100000, '{"' * 40000, "}" * 100000, '[{"a":1},' * 12000, f"{F}json\n{{" * 9000], ids=lambda t: t[:12])
def test_finding_json_stays_quick(text):
    import time
    t = time.perf_counter()
    found(text)
    assert time.perf_counter() - t < 3


# ---------------------------------------------------------------- SC-4: lengths
def runout(**m):
    issues = []
    _, checks = sc.archaeometry({"metrology": {**m, "instrument": "Zeiss CMM", "calibrated": True}, "hypotheses": {"A": .5, "B": .3, "C": .2}}, issues)
    r = checks[0]["result"]["metrology"]
    return r["runout_mm"], r["beyond_freehand_threshold"], issues


@pytest.mark.parametrize("key, value, mm", [
    ("runout_mm", "0.06 mm (60 microns)", 0.06), ("runout_mm", "0.003 inch", 0.0762), ("runout_mm", '0.003"', 0.0762), ("runout", "0.003 in", 0.0762),
    ("runout", "3 thou", 0.0762), ("runout", "3 mil", 0.0762), ("runout_um", "0.06 mm", 0.06), ("runout_um", "60 µm", 0.06), ("runout_um", 60, 0.06),
    ("runout_mm", "60 μm", 0.06), ("runout_mm", "0.006 cm", 0.06), ("runout_mm", "0.06", 0.06), ("runout_mm", 0.06, 0.06), ("runout_mm", "0,125 mm", 0.125),
    ("runout_mm", "0.05 mm - 0.07 mm", 0.06), ("runout_mm", "±0.06 mm", 0.06),
])
def test_runout_uses_the_unit_beside_the_number(key, value, mm):
    got, beyond, issues = runout(**{key: value})
    assert got == pytest.approx(mm) and beyond is False and issues == []


def test_an_unknown_length_unit_is_an_issue():
    got, _, issues = runout(runout_mm="3 furlongs")
    assert got is None and has(issues, "runout_mm", "furlongs", "unit")


# ---------------------------------------------------------------- SC-5: units and number words
def block(**b):
    issues = []
    _, checks = sc.engineering({"blocks": [{"mu": 0.3, **b}]}, issues)
    return checks[0]["result"]["blocks"][0], issues


@pytest.mark.parametrize("fields, tonnes", [
    ({"mass_t": 70}, 70), ({"mass_t": "70"}, 70), ({"mass_t": "800 kg"}, 0.8), ({"mass_kg": "80 t"}, 80), ({"mass_kg": 5000}, 5),
    ({"mass": "5000 lb"}, 2.26796), ({"mass_t": "1 200"}, 1200), ({"mass_t": "1,200,000"}, 1200000), ({"mass_t": "2.5 million"}, 2500000),
    ({"mass_t": "1000-1200"}, 1100), ({"mass_t": "800 kg to 1.2 t"}, 1), ({"mass_t": "~80 tonnes (est.)"}, 80), ({"mass_t": {"value": 800, "unit": "kg"}}, 0.8),
    ({"volume_m3": "10 x 2 x 2", "density_g_cm3": 2.5}, 100), ({"volume_m3": "10 m x 2 m x 200 cm", "density_g_cm3": 2.5}, 100), ({"volume_m3": "1000 x 200 x 200 cm", "density_g_cm3": 2.5}, 100),
    ({"volume_m3": "10 x 2 x 2 m3", "density_g_cm3": 2.5}, 100),
    ({"volume_m3": 25, "density_kg_m3": 2.7}, 67.5), ({"volume_m3": 25, "density_kg_m3": 2700}, 67.5), ({"volume_m3": 25, "density": "2700 kg/m³"}, 67.5),
    ({"mass_t": "1.5 x 10^3"}, 1500),
])
def test_masses(fields, tonnes):
    row, issues = block(**fields)
    assert row["computed"]["mass_t"] == pytest.approx(tonnes, rel=1e-5) and issues == []


@pytest.mark.parametrize("fields, degrees", [
    ({"incline_deg": 5}, 5), ({"slope": 10}, 10), ({"grade_percent": 10}, 5.71059), ({"grade_percent": "10%"}, 5.71059), ({"slope": "10%"}, 5.71059),
    ({"slope": "1:10"}, 5.71059), ({"slope": "1 in 10"}, 5.71059), ({"incline_deg": "5°"}, 5), ({"incline_deg": "-5"}, -5),
])
def test_slopes(fields, degrees):
    row, issues = block(mass_t=100, **fields)
    assert row["inputs"]["incline_deg"] == pytest.approx(degrees, rel=1e-5) and issues == []


def test_forces_and_areas():
    row, issues = block(mass_t=100, pull_per_person_n="0.2 kN", contact_area_m2="60,000 cm2", claimed_force_n="294 kN")
    assert row["inputs"]["pull_per_person_n"] == [200, 200] and row["computed"]["crew"] == [1472, 1472]
    assert row["inputs"]["contact_area_m2"] == 6 and row["claimed"]["claimed_force_n"]["claimed"] == pytest.approx(294000)
    assert not row["claimed"]["claimed_force_n"]["flagged"] and issues == []


def test_unknown_units_are_reported_not_guessed():
    row, issues = block(volume_m3="10 m x 2 x 200 cm", density_g_cm3=2.5)
    assert row["computed"]["mass_t"] is None and has(issues, "volume_m3", "mixes two units")
    row, issues = block(mass_t="80 cubits")
    assert row["computed"]["mass_t"] is None and has(issues, "mass_t", "cubits", "unit")
    row, issues = block(mass_t=100, claimed_force_n="294 zorks")
    assert row["claimed"] == {} and has(issues, "claimed_force_n", "zorks", "unit")


def test_weathering_units():
    issues = []
    _, checks = sc.weathering({
        "dissolution": {"area_m2": "0.0012 km2", "depth_m": "60 cm", "coverage_factor": "40%", "q_total_m3": "15 million"},
        "diffusion": {"z1_m": 1.5, "z2_m": 2.5, "t1_years": "4.5 ka", "t2_years": 12500}, "vp_profiles": {"a": 1800, "b": "2.6 km/s"}}, issues)
    r = checks[0]["result"]
    assert r["dissolution"]["inputs"]["area_m2"] == 1200 and r["dissolution"]["inputs"]["depth_m"] == pytest.approx(0.6)
    assert not r["dissolution"]["claimed"]["q_total_m3"]["flagged"]
    assert r["diffusion"]["inputs"]["t1_years"] == 4500 and not r["diffusion"]["claimed"]["t2_years"]["flagged"]
    assert [p["vp_m_s"] for p in r["vp_profiles"]] == [1800, 2600] and issues == []


def test_tool_wear_units():
    issues = []
    _, checks = sc.engineering({"tool_wear": {"granite_removed_cm3": "0.4 m3", "claimed_copper_loss_kg": "0.85 t"}}, issues)
    t = checks[0]["result"]["tool_wear"]
    assert t["removed_cm3"] == pytest.approx(4e5) and not t["claimed"]["claimed_copper_loss_kg"]["flagged"] and issues == []


# ---------------------------------------------------------------- SC-6: dates
NOW = datetime.now().year


@pytest.mark.parametrize("text, years", [
    ("600", (600, 600)), ("1200-1450", (1200, 1450)), (600, (600, 600)), (-9600, (-9600, -9600)), ("-9600", (-9600, -9600)), (0, (0, 0)),
    ("-3200 to -3000", (-3200, -3000)), ("-3200", (-3200, -3200)),
    ("9600 BC", (-9599, -9599)), ("c. 3200 B.C.", (-3199, -3199)), ("9600-8200 BC", (-9599, -8199)), ("AD 600", (600, 600)), ("12,000 BP", (-10050, -10050)),
    ("AD 300 to 600", (300, 600)), ("200-300 AD", (200, 300)),
    ("200 BC - AD 300", (-199, 300)), ("200 BC to 300 AD", (-199, 300)), ("AD 300 - AD 600", (300, 600)), ("500 BC–present", (-499, NOW)),
    ({"from": "9600", "to": "8200 BC"}, (-9599, -8199)), ({"from": 9600, "to": "8200 BC"}, (-9599, -8199)), ({"from": "200 BC", "to": "AD 300"}, (-199, 300)),
    ({"from": 1200, "to": 1450}, (1200, 1450)), ({"from": "3600 BC", "to": None}, (-3599, -3599)),
    ("45-40,000 BP", (-43050, -38050)), ("45,000-40,000 BP", (-43050, -38050)), ("Phase 2 - 3200 BC", (-3199, -3199)),
    ("Pre-Pottery Neolithic A (c. 9600 BC)", (-9599, -9599)), ("late 4th millennium BC (3300-3100 BC)", (-3299, -3099)),
    ("10500 years BP", (-8550, -8550)), ("11600 cal yr BP", (-9650, -9650)), ("11,600 cal BP", (-9650, -9650)), ("12 ka", (-10050, -10050)),
    ("12-10 kya", (-10050, -8050)), ("BC 3200", (-3199, -3199)), ("3rd millennium BC", (-2999, -2000)), ("5th c. BC", (-499, -400)),
    ("12th century AD", (1101, 1200)), ("10th-9th millennium BCE", (-9999, -8000)), ("10 500 BC", (-10499, -10499)),
    ("between 3300 and 3100 BC", (-3299, -3099)), ("Newgrange, Ireland, c. 3200 B.C.", (-3199, -3199)),
])
def test_dates(text, years):
    assert sc._parse_date(text) == years


def test_there_is_no_year_0_bc():
    assert skills._year("0 BC") is None and skills._year("1 BC") == 0 and skills._year("0") == 0
    assert sc.read_date("0 BC") == (None, sc.UNREADABLE) and sc.read_date("1 BC") == ((0, 0), None)


@pytest.mark.parametrize("text", ["6000-4000", "4000-6000", 9600, "9600", {"from": "6000", "to": "4000"}, "200 BC - 300", "4th millennium"])
def test_a_date_that_could_be_bc_or_ad_is_left_undated_with_an_issue(text):
    issues = []
    _, checks = sc.symbols({"symbol_id": "x", "global_occurrences": [{"site": "Tell X", "date": text}],
                            "dual_paradigm_analysis": {"orthodox": "a", "alternative": "b"}}, issues)
    assert checks[0]["result"]["occurrences"][0]["year"] is None
    assert len(issues) == 1 and has(issues, "Tell X", "BC or AD")


def test_age_counts_back_from_1950():
    issues = []
    _, checks = sc.symbols({"symbol_id": "x", "global_occurrences": [{"site": "a", "age": 4500}, {"site": "b", "age": "3200 BC"}],
                            "earliest_known_datum": "3200 BC", "dual_paradigm_analysis": {"orthodox": "a", "alternative": "b"}}, issues)
    assert [o["year"] for o in checks[0]["result"]["occurrences"]] == [-2550, -3199] and issues == []


# ---------------------------------------------------------------- SC-7: verifier dates and the cut at eight
def test_verifier_reads_the_same_dates_and_says_what_it_leaves_out():
    aligns = [{"star": "Sirius", "value": 40, "label": str(k)} for k in range(12)]
    issues = []
    (check,) = skills.archaeo_checks({"target": {"lat": 30}, "orthodox_date": "c. 2560 BC", "alternative_date": "10500 BC", "alignments": aligns}, issues)
    rows = check["result"]["rows"]
    assert len(rows) == 8 and [a["year"] for a in rows[0]["at_years"]] == [-2559, -10499]
    assert len(issues) == 1 and has(issues, "12 alignments", "first 8")

    issues = []
    (check,) = skills.archaeo_checks({"target": {"lat": 30}, "orthodox_date": "2580-2560 B.C.", "alternative_date": "Zep Tepi", "alignments": aligns[:1]}, issues)
    assert [a["year"] for a in check["result"]["rows"][0]["at_years"]] == [-2579, -2559] and has(issues, "alternative_date", "Zep Tepi")
    issues = []
    skills.archaeo_checks({"target": {"lat": 30}, "orthodox_date": 2560, "alternative_date": -10499, "alignments": aligns[:1]}, issues)
    assert has(issues, "orthodox_date", "BC or AD")


# ---------------------------------------------------------------- SC-8: what ancient smiths are known to have done
def process(**entry):
    issues = []
    _, checks = sc.archaeometry({"composition": [entry], "hypotheses": {"A": .5, "B": .3, "C": .2}}, issues)
    return checks[0]["result"]["processes"][0], issues


def test_sintered_platinum_is_documented_and_melted_platinum_is_modern():
    row, issues = process(material="platinum-gold alloy (La Tolita)", method="sintering", required_temp_c=1100)
    assert row["capability"] == "documented" and row["exceeds_documented_ancient_capability"] is False and issues == []
    for entry in ({"material": "platinum", "method": "melting and casting"}, {"material": "pure platinum"}, {"material": "platinum", "required_temp_c": 1770}):
        assert process(**entry)[0]["capability"] == "modern", entry


@pytest.mark.parametrize("entry, capability", [
    ({"material": "alumina ceramic"}, None), ({"material": "meteoritic iron", "method": "cold hammering"}, "documented"),
    ({"material": "crucible steel (wootz)", "required_temp_c": 1400}, "documented"), ({"material": "aluminium bronze"}, "modern"),
    ({"material": "aluminum"}, "modern"), ({"material": "titanium"}, "modern"), ({"material": "wrought iron", "required_temp_c": 1200}, "documented"),
])
def test_materials_match_by_whole_word(entry, capability):
    row, issues = process(**entry)
    assert row["capability"] == capability and issues == []
    assert not (entry["material"].startswith("meteoritic") and row["table_c"])


def test_each_kind_of_temperature_is_compared_with_its_own():
    assert process(material="copper", smelting_temp_c=1200)[1] == [] and process(material="iron", melting_point_c=1538)[1] == []
    assert has(process(material="copper", melting_point_c=600)[1], "1,085 °C") and has(process(material="copper", required_temp_c=600)[1], "1,085 °C")


def test_temperatures_in_other_scales():
    row, issues = process(material="copper", required_temp_c="1985 F")
    assert row["stated_c"] == pytest.approx(1085) and issues == []
    assert process(material="copper", required_temp_c="1358 K")[0]["stated_c"] == pytest.approx(1084.85)


def test_the_skill_file_gives_platinum_with_its_source():
    text = (ROOT / "skills" / A / "SKILL.md").read_text(encoding="utf-8")
    assert "Titanium / Platinum" not in text and "titanium and platinum" not in text
    assert text.count("https://mci.si.edu/node/1202581") >= 1 and "sinter" in text.lower()


# ---------------------------------------------------------------- SC-9: calibration
@pytest.mark.parametrize("text, calibrated", [
    ("was not calibrated", False), ("The scanner was uncalibrated", False), ("calibration unknown", False), ("calibration not stated", False),
    ("no calibration", False), ("never calibrated", False), ("wasn't calibrated", False), ("Uncalibrated", False), ("none", False),
    ("Checked against a 25 mm gauge block", True), ("ISO 17025", True), ("yes", True), ("Calibrated 2024; drift not stated", True),
])
def test_calibration_statements(text, calibrated):
    assert sc._calibrated(text) is calibrated


# ---------------------------------------------------------------- SC-10: memetic headings
@pytest.mark.parametrize("h", ["## 1. {}", "### 1. **{}**", "**1. {}**", "1) {}", "- **{}**", "## {}", "1. **{}**:", "**{}**:", "{}:", "## Section 1: {}", "# **{}**"])
def test_memetic_headings(h):
    names = ["Original Isolate", "Transmission Vectors", "Modern Presentation", "Inoculation Strategy"]
    out = skills.memetic_sections("\n".join(f"{h.format(n)}\nbody {i}" for i, n in enumerate(names)))
    assert list(out.values()) == [f"body {i}" for i in range(4)]


def test_a_sentence_isnt_a_heading_and_a_contents_list_isnt_a_section():
    text = ("## Original Isolate\nA\nOriginal isolate traits persisted.\n## Transmission Vectors\nv1\nTransmission vectors like radio matter.\nmore\n"
            "## Modern Presentation\nm\n## Inoculation Strategy\ni")
    out = skills.memetic_sections(text)
    assert out["transmission_vectors"] == "v1\nTransmission vectors like radio matter.\nmore" and out["original_isolate"].startswith("A\n")
    contents = "1. Original Isolate\n2. Transmission Vectors\n3. Modern Presentation\n4. Inoculation Strategy\n\nIntro text.\n\n"
    assert skills.memetic_sections(contents + text) == out


@pytest.mark.parametrize("text", [" " * 110000, "\n" * 110000, "** " * 35000, "Original Isolate " * 6000], ids=lambda t: repr(t[:4]))
def test_finding_headings_stays_quick(text):
    import time
    t = time.perf_counter()
    skills.memetic_sections(text)
    assert time.perf_counter() - t < 2


# ---------------------------------------------------------------- SC-11: graph ids
def test_graph_ids_match_between_nodes_and_edges():
    issues = []
    g = skills.clean_graph({"nodes": [{"id": 0, "label": "A"}, {"id": 1, "label": "B"}], "edges": [{"source": 0, "target": 1}, {"from": 1, "to": 0}]}, issues)
    assert [n["id"] for n in g["nodes"]] == ["0", "1"] and [(e["source"], e["target"]) for e in g["edges"]] == [("0", "1"), ("1", "0")] and issues == []
    g = skills.clean_graph({"nodes": [{"id": " a "}, {"id": "b" * 130}], "edges": [{"source": " a ", "target": "b" * 130}]}, issues)
    assert len(g["edges"]) == 1 and issues == []


# ---------------------------------------------------------------- SC-12: score scales
def scores(h):
    issues = []
    _, checks = sc.archaeometry({"hypotheses": h}, issues)
    return [checks[0]["result"]["hypotheses"][k]["score"] for k in "ABC"], issues


def test_scores_out_of_ten_or_a_hundred_keep_their_order():
    assert scores({"A": "7/10", "B": "6/10", "C": "1/10"}) == ([0.7, 0.6, 0.1], [])
    got, issues = scores({"A": 60, "B": 30, "C": 10})
    assert got == [0.6, 0.3, 0.1] and has(issues, "percent")
    got, issues = scores({"A": 7, "B": 6, "C": 1})
    assert got == [None, None, None] and has(issues, "out of")
    assert scores({"A": 0.6, "B": 0.3, "C": 0.1}) == ([0.6, 0.3, 0.1], []) and scores({"A": "60%", "B": "30%", "C": 0.1}) == ([0.6, 0.3, 0.1], [])


def test_scorecard_scores_use_one_scale():
    issues = []
    _, checks = sc.orchestrator({"site_or_artifact_id": "X", "dual_paradigm_scorecard": {
        "orthodox_model": {"feasibility_score": 70}, "alternative_model": "65"}}, issues)
    card = checks[-1]["result"]
    assert card["orthodox"]["feasibility_score"] == 0.7 and card["alternative"]["feasibility_score"] == 0.65 and has(issues, "percent")
    _, checks = sc.orchestrator({"site_or_artifact_id": "X", "dual_paradigm_scorecard": {"orthodox_model": "7/10", "alternative_model": "8 out of 10"}}, [])
    assert checks[-1]["result"]["orthodox"]["feasibility_score"] == 0.7 and checks[-1]["result"]["alternative"]["feasibility_score"] == 0.8


# ---------------------------------------------------------------- SC-13, DOC-8: the documents match the app
@pytest.mark.parametrize("path", sorted((ROOT / "skills").glob("*/SKILL.md")), ids=lambda p: p.parent.name)
def test_evidence_example_shows_authors_as_a_list(path):
    text = path.read_text(encoding="utf-8")
    assert '"authors", ' not in text


def test_analysis_contract_matches_the_api():
    from app.main import AnalysisIn
    contract = json.loads((ROOT / "docs" / "contracts" / "analysis.schema.json").read_text(encoding="utf-8"))
    assert contract["additionalProperties"] is False and set(contract["properties"]) == set(AnalysisIn.model_fields)
    assert "60,000" in contract["properties"]["text"]["description"]


# ---------------------------------------------------------------- SC-15, SC-16
def test_a_dossier_found_by_name_uses_that_records_latitude(client):
    d = {"site_or_artifact_id": "Great Pyramid of Giza", "archaeoastronomy": {
        "orthodox_date": "2560 BC", "alignments": [{"star": "Alnitak", "value": 45, "side": "south"}]}}
    a = file(client, O, d).json()
    assert a["site_id"] == "SITE-Q37200" and "alignment" in [c["kind"] for c in a["engine_checks"]]
    assert has(a["issues"], "Filed on") and not has(a["issues"], "latitude")


def test_an_assumed_diffusivity_isnt_saved_as_the_skills():
    payload, _ = sc.weathering({"diffusion": {"z1_m": 1, "z2_m": 2, "t1_years": 100}}, [])
    assert "d1" not in payload["diffusion"] and "d2" not in payload["diffusion"]
    payload, _ = sc.weathering({"diffusion": {"z1_m": 1, "z2_m": 2, "d1": 3, "t1_years": 100}}, [])
    assert payload["diffusion"]["d1"] == 3 and "d2" not in payload["diffusion"]


# ---------------------------------------------------------------- every issue stays one plain sentence
def test_issues_read_as_single_sentences():
    issues = []
    sc.engineering({"blocks": [{"mass_t": "80 cubits", "claimed_force_n": "9 zorks"}]}, issues)
    sc.symbols({"symbol_id": "x", "global_occurrences": [{"site": "a", "date": "6000-4000"}, {"site": "b", "date": "AD 2900"}]}, issues)
    scores({"A": 7, "B": 6, "C": 1})
    found("x " + '{"blocks":[{"a" 1}]}')
    for i in issues:
        assert i.endswith(".") and not re.search(r"[.;]\s+[A-Z][a-z]", i), i
    assert has(issues, "AD 2900")


# ---------------------------------------------------------------- second review
def test_a_megagram_is_a_tonne():
    assert sc._measure("800 Mg", "mass", "t")[0] == (800, 800) and sc._measure("800 mg", "mass", "kg")[0] == (pytest.approx(8e-4), pytest.approx(8e-4))
    assert sc._measure("2.7 Mg/m3", "density", "g/cm3")[0] == sc._measure("2.7 Mg per m³", "density", "g/cm3")[0] == (2.7, 2.7)


@pytest.mark.parametrize("method, temp, capability", [
    ("sintering: grains bonded by molten gold", None, "documented"), ("sintered with pure gold", 1000, "documented"),
    ("sintered below its melting point", None, "documented"), ("hammered and annealed below its melting point", None, "documented"),
    ("alloyed with pure gold by hammering", None, "documented"), ("sintered", 1700, "modern"), ("melted and cast", None, "modern"),
    ("not sintered but melted", None, "modern"),
])
def test_platinum_by_method(method, temp, capability):
    assert process(material="platinum-gold alloy", method=method, **({"required_temp_c": temp} if temp else {}))[0]["capability"] == capability


@pytest.mark.parametrize("text", ["10.500 BC", "c. 12.000 BP", "12.000-10.000 BP", "Layer 4 (10.500 BC)", "Giza, 10.500 BC", {"from": "10.500 BC", "to": "8000 BC"}])
def test_dotted_thousands_in_a_date_are_refused(text):
    span, why = sc.read_date(text)
    assert span is None and "dot" in why
    issues = []
    _, checks = sc.symbols({"symbol_id": "x", "global_occurrences": [{"site": "Tell X", "date": text}],
                            "dual_paradigm_analysis": {"orthodox": "a", "alternative": "b"}}, issues)
    assert checks[0]["result"]["undated"] == 1 and len(issues) == 1 and has(issues, "Tell X", "dot")
    assert sc.read_date("10.5 ka") == ((-8550, -8550), None) and sc.read_date("10,500 BC") == ((-10499, -10499), None)


@pytest.mark.parametrize("text", ["wasn't calibrated", "hasn't been calibrated", "wasn’t calibrated", "hasn’t been calibrated", "isn't yet calibrated",
                                  "has not been calibrated", "had never been calibrated", "not independently calibrated"])
def test_negated_calibration(text):
    assert sc._calibrated(text) is False and sc._calibrated(f"The scanner {text}") is False


@pytest.mark.parametrize("text, degrees", [
    ("5° (8.7%)", 5), ("8.7% (5°)", 4.97221), ("5° (1:11)", 5), ("5°, 8.7%", 5), ("10 percent", 5.71059), ("10 per cent", 5.71059), ("10%", 5.71059),
    ("5-15%", 5.71059), ("10% (1 in 10)", 5.71059), ("-10%", -5.71059), ("1:10", 5.71059), ("5", 5),
])
def test_slope_text(text, degrees):
    assert sc._slope(text, False) == (pytest.approx(degrees, rel=1e-5), None)


@pytest.mark.parametrize("text, years", [
    ("20-25,000 years ago", (-23050, -18050)), ("around 20-25,000 years ago", (-23050, -18050)), ("Dated 20-25,000 BP", (-23050, -18050)),
    ("10-12,000 BC", (-11999, -9999)), ("45-40,000 BP", (-43050, -38050)), ("Phase 2 - 3000 BC", (-2999, -2999)), ("Phase 2 - 3200 BC", (-3199, -3199)),
    ("200-1000 BC", (-999, -199)),
])
def test_shorthand_thousands_rise_or_fall(text, years):
    assert sc.read_date(text) == (years, None)


def test_shorthand_thousands_in_an_age():
    assert sc.read_date("20-25,000", "BP") == ((-23050, -18050), None)


def test_meganewtons_are_not_millinewtons():
    assert sc._measure("1.2 MN", "force", "n")[0] == (1.2e6, 1.2e6) and sc._measure("1.2 MN", "force", "kn")[0] == (1200, 1200)
    assert sc._measure("5 mN", "force", "n")[:2] == (None, "has a unit the app doesn't know ('mn'), so it wasn't used")


@pytest.mark.parametrize("text", ["200 N/man", "200 N per person", "200 N / hauler", "0.2 kN per worker"])
def test_a_figure_per_person_keeps_its_unit(text):
    row, issues = block(mass_t=100, pull_per_person_n=text)
    assert row["inputs"]["pull_per_person_n"] == [200, 200] and issues == []


def test_nesting_stops_at_the_cap_and_is_reported():
    def nest(n):
        v = "core"
        for _ in range(n):
            v = [v]
        return v

    found = set()
    assert skills.clean_json(nest(skills.MAX_NESTING), found) == nest(skills.MAX_NESTING) and found == set()
    assert "core" not in json.dumps(skills.clean_json(nest(skills.MAX_NESTING + 1), found)) and found == {"nesting"}
    raw = '{"nodes":[{"id":"a"}],"edges":[],"lenses":' + "[" * 200 + "1" + "]" * 200 + "}"
    _, payload, _, issues = skills.normalise(D, fenced(raw), None)
    assert has(issues, "nested too deeply") and "1" not in json.dumps(payload["lenses"]) and skills.MAX_NESTING <= 100
