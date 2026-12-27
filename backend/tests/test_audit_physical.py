"""Stone, wear and sound: the shipped measurements and the sums the app does with them."""
import json
from pathlib import Path

import pytest

from app import materials
from app import skill_checks as sc

PHYSICAL = Path(__file__).resolve().parents[1] / "seed" / "physical"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    db = tmp_path_factory.mktemp("physical") / "td.db"
    with TestClient(create_app(Settings.from_env(overrides={"database_url": f"sqlite:///{db}", "llm_mode": "fake", "sites_seed": "curated", "sites_refresh_days": 0}))) as c:
        yield c


# ---------------------------------------------------------------- what ships
def test_the_open_licence_sources_are_credited():
    root = PHYSICAL.parents[2]
    notices, readme = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8"), "".join((root / p).read_text(encoding="utf-8") for p in ("README.md", "docs/REFERENCE.md"))
    for doi in ("10.1038/s41598-026-49962-6", "10.1038/s41598-026-54151-6", "10.1186/s40494-020-0356-9", "10.1038/s41598-023-47423-y", "10.1121/1.4998721", "10.1017/S0956536126101011", "10.5194/esurf-3-441-2015", "10.16904/envidat.211"):
        assert doi in notices, doi
    assert "CC BY 4.0" in notices.split("## Measurements of stone, wear and sound")[1] and "seed/physical" in readme and "/api/measurements" in readme
    kinds = [r["kind"] for r in {r["key"]: r for p in measurements.load().places for x in p.get("parts", []) for r in x["results"]}.values()]
    ways = len({d["id"] for p in measurements.load().places for d in p.get("differences", [])})
    assert f"{len(measurements.load().places)} places" in readme and f"{len(kinds)} sound and vibration results ({kinds.count('measured')} measured, {kinds.count('calculated')} calculated, {kinds.count('claimed')} claimed)" in readme
    assert f"{ways} differences" in readme and f"{len(materials.load().stones)} stones" in readme


def test_nothing_marked_private_ships():
    for path in PHYSICAL.glob("*.json"):
        text = path.read_text(encoding="utf-8").lower()
        assert "konietzky" not in text and "internal use" not in text and "tu-freiberg" not in text, path.name


def test_every_stone_figure_has_a_source_a_basis_and_a_check():
    lib = materials.load()
    rows = [(m["id"], r) for m in lib.stones for r in [*m.get("rows", []), *m.get("composition", [])]]
    assert len(rows) > 170
    for mid, r in rows:
        assert r["src"] in lib.sources, mid
        assert r["basis"] in ("read", "secondhand") and r["check"] in ("ok", "corrected", "unconfirmed"), mid
        assert lib.sources[r["src"]].get("url"), r["src"]


# ---------------------------------------------------------------- looking a stone up
@pytest.mark.parametrize("text, stone", [
    ("Globigerina limestone", "globigerina_limestone"), ("Aswan red granite", "aswan_pink_granite"), ("Rano Raraku tuff", "rano_raraku_tuff"),
    ("Silsila sandstone blocks", "silsila_sandstone"), ("granite", "granite_generic"), ("fine limestone", "limestone_generic"), ("sandstone", "sandstone_generic"),
    ("quartzite", "quartzite_generic"), ("tuff", "tuff_class"), ("Stonehenge sarsen", "sarsen"), ("Assiut limestone", "assiut_limestone"), ("cheese", None), ("", None), (None, None),
])
def test_a_stone_is_found_by_the_words_people_use(text, stone):
    found = materials.find(text)
    assert (found and found["id"]) == stone


def test_a_stone_with_its_own_tests_uses_them():
    v = materials.value("globigerina_limestone", "bulk_density")
    assert v["low"] == 1.63 and v["high"] == 1.851 and not v["estimate"] and v["unit"] == "g/cm3"


def test_a_stone_without_tests_borrows_and_says_so():
    v = materials.value("aswan_pink_granite", "ucs_dry")
    assert v["estimate"] and v["low"] == 91.76 and v["high"] == 242.13
    assert "estimate from a similar stone" in v["label"].lower()
    assert set(v["from"]) == {"allaqi_pink_granite", "eastern_desert_granite"}


def test_figures_printed_without_a_unit_never_reach_a_sum():
    v = materials.value("mokattam_limestone", "ucs_dry")
    assert v["estimate"] and v["high"] < 20 and "great_pyramid_backing_limestone" in v["from"]


def test_giza_stone_has_its_own_tests():
    assert materials.find("Giza limestone")["id"] == "great_pyramid_backing_limestone"
    d, c = materials.value("great_pyramid_backing_limestone", "bulk_density"), materials.strength("great_pyramid_backing_limestone", "crush")
    assert (d["low"], d["high"], d["estimate"], d["checked"]) == (1.99, 2.21, False, True) and (c["low"], c["high"]) == (10.2, 15.23)


def test_wet_strength_is_below_dry_strength():
    own = materials.strength("sohag_limestone", "crush", wet=True)
    assert own["low"] == own["high"] == 13.5 and not own["estimate"]
    guess = materials.strength("menga_breccia", "crush", wet=True)
    dry = materials.strength("menga_breccia", "crush")
    assert guess["estimate"] and guess["low"] < dry["low"] and guess["high"] < dry["high"]


def test_a_near_stone_beats_a_far_one():
    v = materials.strength("tura_limestone", "bend")
    assert v["from"] == ["helwan_limestone"] and v["low"] == 2.63 and v["property"] == "tensile_dry"


def test_a_kind_of_rock_gives_the_range_of_everything_tested():
    v = materials.value("limestone_generic", "bulk_density")
    assert v["low"] == 1.63 and v["high"] == 2.75 and v["estimate"] and "general figure" in v["label"].lower()


def test_metals_never_borrow_from_each_other():
    assert materials.value("bronze", "bulk_density") is None and materials.value("gold", "bulk_density")["low"] == 19.32


def test_no_figure_is_none_not_a_guess():
    assert materials.value("laterite", "ucs_dry") is None and materials.strength("laterite", "crush") is None


# ---------------------------------------------------------------- beams and columns
def test_a_beam_under_its_own_weight():
    # 3 ρ g L² / 4 h: 2.0 g/cm³, 4 m clear span, 1 m deep = 0.2354 MPa
    b = materials.beam(4, 1, (2.0, 2.0))
    assert b["low"] == pytest.approx(0.23544, rel=1e-3) and b["low"] == b["high"]
    # 100 t spread along a beam 1 m wide adds 3 P L / 4 b h² = 2.943 MPa
    assert materials.beam(4, 1, (2.0, 2.0), width_m=1, load_t=100)["low"] == pytest.approx(0.23544 + 2.943, rel=1e-3)


def test_a_column_under_its_own_weight():
    c = materials.column(10, (2.5, 2.5))
    assert c["low"] == pytest.approx(0.24525, rel=1e-3)
    assert materials.column(10, (2.5, 2.5), area_m2=2, load_t=100)["low"] == pytest.approx(0.24525 + 0.4905, rel=1e-3)


# ---------------------------------------------------------------- the engineering skill's check
def _run(block):
    issues = []
    _, checks = sc.engineering({"blocks": [block]}, issues)
    return checks[0]["result"]["blocks"][0], issues


def test_plain_stone_words_keep_their_range():
    for word, rng in {"granite": [2.6, 2.8], "limestone": [2.3, 2.6], "andesite": [2.5, 2.8], "basalt": [2.9, 3.1], "Aswan red granite": [2.6, 2.8], "Tura limestone": [2.3, 2.6]}.items():
        row, _ = _run({"material": word, "volume_m3": 10})
        assert row["inputs"]["density_range_g_cm3"] == rng and row["computed"]["mass_t"] == pytest.approx(5 * sum(rng))


def test_a_tested_stone_uses_its_own_density_and_names_it():
    row, issues = _run({"material": "Globigerina limestone", "volume_m3": 10})
    assert row["inputs"]["density_range_g_cm3"] == [1.63, 1.851]
    said = " ".join(row["assumed"])
    assert "Globigerina" in said and "1.63 to 1.85" in said


def test_a_stone_the_app_did_not_know_now_has_a_density():
    row, issues = _run({"material": "Silsila sandstone", "volume_m3": 10})
    assert row["inputs"]["density_range_g_cm3"] == [1.76, 1.91] and not any("known material" in i for i in issues)
    row, _ = _run({"material": "volcanic tuff", "volume_m3": 10})
    assert "general figure for this rock" in " ".join(row["assumed"]).lower()
    row, _ = _run({"material": "Pumapunku sandstone", "volume_m3": 10})
    assert "estimate from a similar stone" in " ".join(row["assumed"]).lower()


def test_a_given_density_still_wins():
    row, _ = _run({"material": "Globigerina limestone", "density_g_cm3": 2.5, "volume_m3": 10})
    assert row["inputs"]["density_g_cm3"] == 2.5 and row["computed"]["mass_t"] == 25


def test_beams_and_columns_are_checked_dry_and_wet():
    issues = []
    payload, checks = sc.engineering({"members": [
        {"label": "Roof slab", "type": "beam", "material": "Globigerina limestone", "span_m": 3, "depth_m": 0.4},
        {"label": "Pier", "type": "column", "material": "Sohag limestone", "height_m": 20, "area_m2": 1, "load_t": 2000}]}, issues)
    slab, pier = checks[0]["result"]["members"]
    assert slab["computed"]["stress_mpa"][0] == pytest.approx(3 * 1630 * 9.81 * 9 / (4 * 0.4) / 1e6, rel=1e-3)
    assert slab["computed"]["dry"]["strength_mpa"] == [1.1, 4.7] and slab["computed"]["wet"]["strength_mpa"] == [1.2, 3.7]
    assert slab["computed"]["dry"]["verdict"] == "holds"
    # 2,000 t on 1 m² is 19.6 MPa: under the dry 40.27, over the wet 13.5
    assert pier["computed"]["dry"]["verdict"] == "holds" and pier["computed"]["wet"]["verdict"] == "fails"
    assert payload["members"][1]["load_t"] == 2000


def test_odd_beams_never_break_filing():
    for bad in ({"members": 3}, {"members": [None, 5, {}]}, {"members": [{"type": "beam", "span_m": "x", "depth_m": -1}]}, {"members": [{"type": "column", "height_m": 1e400}]},
                {"members": {"type": "beam", "material": "laterite", "span_m": 3, "depth_m": 1}}):
        issues = []
        sc.engineering(bad, issues)
        assert issues


# ---------------------------------------------------------------- over the web
def test_the_stone_list_and_one_stone(client):
    r = client.get("/api/materials", params={"q": "granite"}).json()
    assert r["total"] >= 5 and {"id", "name", "rock", "density", "crush", "sites"} <= set(r["items"][0])
    one = client.get("/api/materials/aswan_pink_granite").json()
    assert one["figures"]["ucs_dry"]["estimate"] and one["sites"] and one["note"]
    assert client.get("/api/materials/nope").status_code == 404


def test_a_site_lists_its_stones_with_a_source(client):
    p = client.get("/api/sites/SITE-Q39671/physical").json()
    assert p["stones"] and all(s["source"]["url"] for s in p["stones"])
    assert {"sarsen"} <= {s["id"] for s in p["stones"]}
    empty = client.get("/api/sites/SITE-Q1478558/physical").json()  # Stones of Stenness
    assert empty["stones"] == [] and "no source" in empty["stones_note"].lower()
    assert client.get("/api/sites/SITE-NOPE/physical").status_code == 404


# ---------------------------------------------------------------- wear over time
from app import erosion  # noqa: E402

GIZA = {"region": "giza", "rate_class": "soft_limestone"}


def test_the_validation_record_can_be_worked_out_again():
    v = erosion.load().validation
    assert v == json.loads(json.dumps(erosion.validate()))
    assert (v["inside"], v["total"]) == (9, 12) == (sum(r["inside"] for r in v["results"]), len(v["results"]))
    assert not any("Pyramid" in r["structure"] for r in v["results"])  # nobody measured a depth there, so it can be neither hit nor miss
    assert "9 fell inside" in erosion.record()["text"] and "17 times too low" in erosion.record()["text"]


def test_loss_for_an_age_matches_the_worked_example():
    # The researcher's own run: soft limestone, any process, Khafre 11 / 114 / 1226 mm; 7000 BC 28 / 284 / 2948 mm
    p = erosion.load().presets["sphinx"]
    r = erosion.run({**GIZA, "exposure": p["exposure"], "starts": [{"year": -2500}, {"year": -7000}]})
    k, s = r["starts"]
    assert k["loss_mm"]["median"] == pytest.approx(114, rel=0.12) and k["loss_mm"]["p5"] == pytest.approx(11, rel=0.2) and k["loss_mm"]["p95"] == pytest.approx(1226, rel=0.2)
    assert s["loss_mm"]["median"] == pytest.approx(284, rel=0.12) and k["open_years"]["median"] == pytest.approx(1806, rel=0.03)
    assert k["rain_only_mm"]["median"] == pytest.approx(1.1, abs=0.2) and s["rain_only_mm"]["median"] == pytest.approx(6.5, abs=0.7)


def test_the_same_question_gets_the_same_answer():
    q = {**GIZA, "starts": [{"year": -2500}], "measured_mm": [900, 1100]}
    assert erosion.run(q) == erosion.run(q)


def test_age_for_a_measured_loss_and_how_well_each_date_fits():
    p = erosion.load().presets["sphinx"]
    q = {**GIZA, "exposure": p["exposure"], "starts": p["starts"], "measured_mm": [1000, 1000]}
    r = erosion.run(q)
    a = r["age"]
    assert a["from"] == -100_000 and a["reaches_oldest"] and "Dates before 100,000 BC" in r["age_note"]  # the range runs into the oldest date the app allows, and says so
    assert a["to"] > -2500 and a["tried_to"] == 2026  # Khafre's date is inside what was tried, not cut off by it
    fit = {s["year"]: s["fit"] for s in r["starts"]}
    assert max(fit.values()) <= 1 and fit[-7000] > fit[-2500] > 0  # deep loss suits an older start, by a modest factor
    early = erosion.run({**q, "end_year": -1400})
    fit = {s["year"]: s["fit"] for s in early["starts"]}
    assert fit[-7000] / fit[-2500] > 5  # the older side's strongest case: loss already there before 1400 BC


@pytest.mark.parametrize("starts, tried, end", [([-7000, -2500], (-12000, -2500), 2026), ([-7000, -2500], (-6000, -5000), 2026), ([1500, 1950], (1000, 1500), 2026), ([-20000], None, 2026), ([1000], (-500, 900), 1100)])
def test_every_date_compared_lies_inside_the_dates_tried(starts, tried, end):
    q = {**GIZA, "starts": [{"year": y} for y in starts], "measured_mm": [300, 300], "end_year": end, **({"try_from": tried[0], "try_to": tried[1]} if tried else {})}
    r = erosion.run(q)
    a = r["age"]
    assert a["tried_from"] == -100_000 and a["tried_to"] == end  # whatever was asked for


@pytest.mark.parametrize("text, rock", [
    ("pink granite blocks stored near Gebel el-Silsila", "granite"), ("limestone from the slope below the Gebel el-Silsila quarries", "limestone"), ("basalt paving beside the Aswan pink granite quarry road", "basalt"),
    ("Gebel el-Silsila", "sandstone"), ("Gebel el-Silsila sandstone", "sandstone"), ("Assiut limestone", "limestone"),
])
def test_a_place_name_never_overrides_the_rock_that_is_named(text, rock):
    assert materials.find(text)["rock"] == rock


def test_the_sums_use_the_named_rock_for_weight_and_strength():
    _, row = sc._member({"type": "beam", "material": "pink granite blocks stored near Gebel el-Silsila", "span_m": 5, "depth_m": 1}, 0, None, "", [])
    assert "granite" in row["inputs"]["stone"].lower() and row["inputs"]["density_g_cm3"][0] > 2.5
    assert "granite" in sc._stone_density("pink granite blocks stored near Gebel el-Silsila", "granite")[1].lower()


def test_a_pulling_test_is_never_called_a_bending_strength():
    kinds = set()
    for m in materials.load().stones:
        for wet in (False, True):
            v = materials.strength(m["id"], "bend", wet=wet)
            if v:
                rows = {r["p"].split("_")[0] for i in v["from"] for r in materials.load().stone[i].get("rows", []) if r["p"].split("_")[0] in ("tensile", "flexural")}
                kinds.add(v["test"])
                assert v["test"] in ("pull", "bend", "bend and pull") and (rows != {"tensile"} or v["test"] == "pull"), m["id"]
    assert "pull" in kinds and materials.strength("tura_limestone", "crush")["test"] == "crush"
    _, row = sc._member({"type": "beam", "material": "Tura limestone", "span_m": 3, "depth_m": 0.6}, 0, None, "", [])
    assert row["computed"]["dry"]["test"] == "pull" and any("pulling" in a.lower() for a in sc.MEMBER_ASSUMPTIONS)


def test_one_stone_gets_one_answer(client):
    """The Sphinx's own page, its stone's page and the wear page reckon it as the same kind of stone, and say which."""
    site = client.get("/api/sites/SITE-Q130958/physical").json()
    stone = next(x for x in site["stones"] if x["id"] == "mokattam_limestone")["wear"]
    page = client.get("/api/materials/mokattam_limestone").json()["wear"]
    p = erosion.load().presets["sphinx"]
    ask = lambda **q: client.post("/api/erosion", json={"starts": [{"year": 1026}], "region": p["region"], **q}).json()  # noqa: E731
    by_stone, by_kind = ask(stone=p["stone"]), ask(rate_class=p["rate_class"])
    assert stone["kind"] == page["kind"] == by_stone["rate"]["kind"] == by_kind["rate"]["kind"] == "soft_limestone"
    assert stone["per_1000_years"] == by_stone["starts"][0]["loss_mm"] == by_kind["starts"][0]["loss_mm"]
    assert "soft limestone" in stone["note"] and "Mokattam" in by_stone["rate"]["stone"]["name"]


def test_the_test_record_never_stands_beside_a_kind_it_did_not_test(client):
    tested = {erosion.GROUP[r["rock"]] for r in erosion.load().validation["results"]}
    for kind in erosion.CLASSES:
        text = client.post("/api/erosion", json={"rate_class": kind, "starts": [{"year": 0}]}).json()["validation"]["text"]
        assert ("9 fell inside" in text) == (kind in tested) and ("its rate has not been tested" in text) == (kind not in tested), kind
    assert "soft_limestone" not in tested
    assert "9 fell inside" not in client.post("/api/erosion", json={"rate": [1, 2], "starts": [{"year": 0}]}).json()["validation"]["text"]
    texts = client.get("/api/sites/SITE-Q130958/physical").json()["test_record"]["text"]
    assert "its rate has not been tested" in texts and "Soft limestone" in texts
    khufu = client.get("/api/sites/SITE-Q37200/physical").json()["test_record"]["text"]
    assert "9 fell inside" in khufu and "Soft limestone" in khufu


def test_the_range_says_when_it_runs_into_either_end():
    young = erosion.run({"rate": [90, 110], "starts": [{"year": -2500}], "measured_mm": [12, 12], "try_from": -12000, "try_to": 1700})
    assert 1700 < young["age"]["from"] < 1906 < young["age"]["to"] < 2026 and young["age_note"] is None  # nothing is cut off at the youngest date asked for
    old = erosion.run({"rate": [10, 11], "starts": [{"year": -2500}], "measured_mm": [900, 900], "try_from": -12000, "try_to": 1900})
    assert old["age"]["reaches_oldest"] and old["age"]["from"] == -100_000 and "Dates before 100,000 BC" in old["age_note"]


def test_a_loss_the_model_cannot_reach_gives_no_age():
    r = erosion.run({"rate_class": "carbonate", "region": "giza", "process": "rain", "starts": [{"year": -2500}], "measured_mm": [5000, 5000]})
    assert r["age"] is None and "can't reach" in r["age_note"]


def test_burial_runoff_and_your_own_rate():
    base = {"rate": [99.9, 100.1], "starts": [{"year": 1026}], "end_year": 2026}
    assert erosion.run(base)["starts"][0]["loss_mm"]["median"] == pytest.approx(100, rel=0.02)
    buried = {**base, "exposure": [{"from": 1026, "to": 2026, "low": 0, "high": 0}]}
    assert erosion.run(buried)["starts"][0]["loss_mm"]["median"] == 0
    assert erosion.run({**buried, "buried_share": 0.5})["starts"][0]["loss_mm"]["median"] == pytest.approx(50, rel=0.02)
    wet = {**base, "rain": [{"from": 0, "to": 2026, "low": 600, "typical": 600, "high": 600}], "process": "rain"}
    assert erosion.run({**wet, "runoff": 4})["starts"][0]["loss_mm"]["median"] > 1.9 * erosion.run(wet)["starts"][0]["loss_mm"]["median"]


def test_erosion_is_quick():
    import time

    p = erosion.load().presets["sphinx"]
    q = {**GIZA, "exposure": p["exposure"], "starts": p["starts"], "measured_mm": [1000, 1000], "try_from": -12000, "try_to": 1900}
    erosion.run(q)
    t = min(_timed(lambda: erosion.run({**q, "runoff": 1 + i / 100}), time) for i in range(3))
    assert t < 0.4  # under 0.2 s on the build machine; this leaves room for a slow one


def _timed(f, time):
    t = time.perf_counter()
    f()
    return time.perf_counter() - t


@pytest.mark.parametrize("bad, words", [
    ({"starts": [{"year": -2500}]}, "stone"), ({"stone": "laterite", "starts": [{"year": 0}]}, "no field record"), ({"rate_class": "tuff", "region": "atlantis", "starts": [{"year": 0}]}, "region"),
    ({"rate_class": "tuff", "starts": [{"year": 2030}]}, "before"), ({"rate_class": "tuff", "process": "rain", "starts": [{"year": 0}]}, "rain"), ({"rate_class": "tuff", "starts": []}, "date"),
])
def test_what_it_cannot_work_with_is_said_plainly(bad, words):
    with pytest.raises(erosion.ErosionError) as e:
        erosion.run(bad)
    assert words in str(e.value).lower()


def test_wear_over_the_web(client):
    info = client.get("/api/erosion").json()
    assert info["validation"]["total"] == 12 and info["presets"][0]["id"] == "sphinx" and {"id", "name", "slices"} <= set(info["climates"][0])
    sides = {s["side"] for s in info["presets"][0]["starts"]}
    assert sides == {"alternative", "mainstream"}
    r = client.post("/api/erosion", json={**GIZA, "starts": [{"year": -2500, "label": "Khafre"}]})
    assert r.status_code == 200
    out = r.json()
    assert out["starts"][0]["label"] == "Khafre" and out["validation"]["untested"] == ["soft_limestone"] and out["cannot_settle"]
    assert client.post("/api/erosion", json={"starts": [{"year": 1}]}).status_code == 422
    assert client.post("/api/erosion", json={**GIZA, "starts": [{"year": -10**9}]}).status_code == 422


def test_a_site_says_how_fast_its_stone_wears(client):
    p = client.get("/api/sites/SITE-Q39671/physical").json()
    s = next(x for x in p["stones"] if x["wear"] and x["wear"]["per_1000_years"])
    w = s["wear"]["per_1000_years"]
    assert w["p5"] < w["median"] < w["p95"]
    assert s["wear"]["since"] and {"label", "side", "loss_mm"} <= set(s["wear"]["since"][0])
    sarsen = next(x for x in p["stones"] if x["id"] == "sarsen")
    assert sarsen["wear"]["per_1000_years"] is None and "no field record" in sarsen["wear"]["note"].lower()


# ---------------------------------------------------------------- sound and difference maps
from app import measurements  # noqa: E402


def test_every_sound_result_says_what_it_is_who_did_it_and_where_to_read_it():
    lib = measurements.load()
    n = 0
    for p in lib.places:
        for x in p.get("parts", []):
            for r in x["results"]:
                n += 1
                assert r["kind"] in ("measured", "calculated", "claimed") and r["check"] in ("ok", "corrected", "unconfirmed"), (p["id"], x["part"])
                assert r.get("source", {}).get("url") or r.get("source", {}).get("title"), (p["id"], x["part"])
                assert not (r.get("by_app") and r["kind"] == "measured")
    assert n > 240


def test_results_that_disagree_stay_apart():
    king = next(x for x in measurements.one("great-pyramid-of-khufu")["parts"] if x["part"] == "King's Chamber")
    who = {r.get("who") for r in king["results"] if r["kind"] == "measured" and r.get("hz") and r["of"] == "air_sound"}
    assert {"Tom Danley", "Andrew Collins, Rodney Hale", "John Stuart Reid"} <= who


def test_the_second_readers_corrections_ship():
    parts = {x["part"]: x["results"][0] for x in measurements.one("hal-saflieni-hypogeum")["parts"]}
    assert 37.2 in parts["Chamber 20"]["hz"] and parts["Chamber 20"]["check"] == "corrected"
    assert parts["Chamber 18"]["kind"] == "calculated" and "worked out from the room's size" in parts["Chamber 18"]["caveat"]
    mean = next(r for p, r in parts.items() if p.startswith("Mean of the six"))
    assert mean["kind"] == "measured" and len(mean["hz"]) == 9
    smith = [r for x in measurements.one("great-pyramid-of-khufu")["parts"] for r in x["results"] if "Joe Crossley" in (r.get("who") or "")]
    assert [r["hz"] for r in smith] == [[117]]
    wayland = measurements.one("wayland-s-smithy")["parts"][0]["results"][0]
    assert "six chambers together" in wayland["caveat"]


def test_maps_colour_only_what_was_measured():
    for maps in measurements.load().maps.values():
        for m in maps:
            ids = [p["id"] for p in m["parts"]]
            assert len(ids) == len(set(ids)) and m["place"] in measurements.load().place
            for layer in m["layers"]:
                filled = set(layer["values"]) | set(layer.get("peaks") or {})
                assert filled and filled <= set(ids), layer["id"]
                assert layer["kind"] in ("measured", "calculated", "difference", "words") and layer["note"]
                known = {d["id"] for d in measurements.load().place[m["place"]].get("differences", [])}
                assert layer.get("difference") is None or layer["difference"] in known
    rooms = measurements.load().maps["hal-saflieni-hypogeum"][0]
    assert {x["id"]: x["kind"] for x in rooms["layers"]} == {"shared": "calculated", "lowest": "calculated", "off": "difference", "oracle": "measured", "echo": "measured"}
    assert len(rooms["measured"]["hz"]) == 9  # the measured average, shown apart
    khufu = measurements.load().maps["great-pyramid-of-khufu"][0]
    assert khufu["layers"][0]["kind"] == "measured"
    shake = next(x for x in khufu["layers"] if x["id"] == "shake-hz")["values"]
    assert sum(v["n"] for v in shake.values()) == 37
    assert not {"gallery", "relieving-5", "ascending", "antechamber"} & set(shake)  # nobody measured there


def test_explanations_name_their_side_and_own_up_to_the_apps_ideas():
    sides = set()
    for p in measurements.load().places:
        for d in p.get("differences", []):
            assert d["layer"] in measurements.LAYERS and d["why"], d["id"]
            for w in d["why"]:
                sides.add(w["side"])
                assert w["text"] and w.get("by") is not None or w["side"] == "alternative", d["id"]
    assert sides == {"alternative", "mainstream", "physical"}


def reasons(did):
    return next(d for p in measurements.load().places for d in p.get("differences", []) if d["id"] == did)["why"]


def said_by(did, name):
    found = [w for w in reasons(did) if name in (w.get("by") or "")]
    assert found, (did, name)
    return " ".join(w["text"] for w in found).lower(), {w["side"] for w in found}


@pytest.mark.parametrize("did, name, says, never, side", [
    ("d1", "Paul", "nothing about what the builders meant", "knowledge of vibration", "alternative"),
    ("d1", "ELGabry", "stress", "by the builders' design", "mainstream"),
    ("d2", "ELGabry", "speculative", "was matched", "mainstream"),
    ("d3", "Danley", "strengthen", "made to favour", "alternative"),
    ("d4", "Hilbert", "altered states", "healing", "alternative"),
    ("d4", "Collins", "male voice", "himself", "alternative"),
    ("d9", "Devereux and Wozencroft 2013", "may have been", "were chosen", "alternative"),
    ("d11", "Montagu", "poorly centred", "different players, lips", "physical"),
    ("d12", "New Scientist", "weight", "closed the crack", "mainstream"),
    ("sound-2", "Debertolis", "70 or 114", "chosen for", "alternative"),
    ("sound-3", "Till", "ritual power", "made for", "alternative"),
    ("sound-4", "Aaron Watson", "unintended", "may have been used to create", "alternative"),
    ("sound-7", "Abel", "keep together", "offerings", "alternative"),
    ("sound-9", "Debertolis", "affect", "tied to", "alternative"),
    ("sound-10", "Till", "loud rhythmic music", "built as", "alternative"),
    ("sound-10", "Cox", "improbable", "smoother", "mainstream"),
    ("sound-13", "Zalaquett", "designed", "app", "alternative"),
    ("sound-15", "Declercq", "without knowing", "may or may not", "physical"),
    ("carnac_basins_flutes", "Lageat", "older than", "rotted", "physical"),
    ("petra_aspect", "Paradise", "wetting and drying", "morning sun", "physical"),
    ("ta_keo_before_after", "Andre", "daily", "rain swings", "physical"),
    ("hagar_qim_shelter", "Cassar", "can't be sure", "not washed off", "physical"),
])
def test_nobody_is_credited_with_a_view_they_do_not_state(did, name, says, never, side):
    """Each was re-read in its own source; these are the ones that said something else."""
    text, sides = said_by(did, name)
    assert says in text and never not in text and sides >= {side}, text


def test_the_apps_own_ideas_are_not_hung_on_a_name():
    for p in measurements.load().places:
        for d in p.get("differences", []):
            for w in d["why"]:
                by = w.get("by") or "app"
                assert not ("app reasoning" in by or "added by app" in by or "app;" in by or "left open here" in by or "text not read" in by), (d["id"], by)


def the_place(pid):
    return measurements.load().place[pid]


def cell(did, part):
    return next(c for p in measurements.load().places for d in p.get("differences", []) if d["id"] == did for c in d["cells"] if part in c["part"])


def test_kanheri_compares_one_measure():
    """Table 5 of the paper prints T10, T20 and T30; C80 was worked out for the prayer hall only, which is the gap in the other two rows."""
    assert [cell("sound-12", p)["lo"] for p in ("Cave 1", "Cave 3", "Cave 11")] == [2.39, 5.08, 5.6]
    rows = {p["part"]: p["results"][0]["decay"]["list"] for p in the_place("kanheri-caves")["parts"]}
    assert dict(rows["Cave 1"]) == {"T10": 2.632, "T20": 2.3943, "T30": 2.0235} and dict(rows["Cave 11 (Darbar)"])["T20"] == 5.6048


def test_every_tile_says_how_far_its_figure_was_checked():
    for p in measurements.load().places:
        for d in p.get("differences", []):
            for c in d["cells"]:
                assert c["check"] in ("ok", "corrected", "unconfirmed") and c["basis"] in ("read", "secondhand", "abstract"), (d["id"], c)
    assert cell("d1", "King")["check"] == "ok" and cell("d1", "King")["basis"] == "read"
    assert cell("d4", "Sarcophagus")["check"] == "unconfirmed" and cell("d3", "Reid")["basis"] == "secondhand"
    assert cell("petra_aspect", "east")["basis"] == "secondhand" and cell("ta_keo_before_after", "after")["basis"] == "abstract"
    assert cell("d5", "King")["check"] == "unconfirmed"  # words nobody re-read


def test_the_heard_map_says_which_tones_are_quoted_or_not_rechecked():
    heard = next(x for m in measurements.one("great-pyramid-of-khufu")["maps"] for x in m["layers"] if x["id"] == "heard")["values"]
    assert "John Stuart Reid, quoted" in heard["king"]["text"] and heard["king"]["basis"] == "secondhand"
    for m in (m for p in measurements.load().places for m in measurements.one(p["id"])["maps"]):
        for x in m["layers"]:
            for v in x["values"].values() if x["kind"] in ("measured", "words") else ():
                assert v["check"] in ("ok", "corrected", "unconfirmed") and v["basis"] in ("read", "secondhand", "abstract"), (m["id"], x["id"])


def test_a_stones_figures_say_when_they_are_quoted_or_not_rechecked():
    seen = {(f["checked"], f["quoted"]) for m in materials.load().stones for f in (materials.value(m["id"], "bulk_density"), materials.strength(m["id"], "crush")) if f}
    assert {True, False} == {c for c, _ in seen} == {q for _, q in seen}


def test_the_king_s_chamber_echoes_are_not_called_block_sizes():
    d = next(d for p in measurements.load().places for d in p.get("differences", []) if d["id"] == "d7")
    size = d["size"].lower()
    assert "real" not in size and "deep)" not in " ".join(d["parts"]) and "echo" in d["quantity"]
    assert "not measured block sizes" in size and "2.0 m" in size and "2.7 m" in size and "follow-up" in size and "can't tell which" in size and "uneven granite" in size
    assert {c["part"]: c.get("lo") for c in d["cells"]}["Block NW8"] == 1.55


def test_christopher_dunns_tuned_chamber_is_on_file_with_its_source():
    text, sides = said_by("d3", "Christopher Dunn")
    assert "tuned" in text and sides == {"alternative"} and "gizapyramid.com" in next(w for w in reasons("d3") if "Dunn" in w["by"])["source"]["url"]


def test_neither_sides_fit_is_scaled():
    """The fit of each date against a sum done here by hand, and the same whichever side a date is said to be on."""
    import math

    loss, rate, years = 300.0, (30.0, 120.0), {-7000: 9026, -2500: 4526}
    def fits(sides):
        r = erosion.run({"rate": list(rate), "starts": [{"year": y, "side": s} for y, s in zip(years, sides)], "measured_mm": [loss, loss]})
        return {x["year"]: x["fit"] for x in r["starts"]}
    a, b, none = fits(("alternative", "mainstream")), fits(("mainstream", "alternative")), fits((None, None))
    assert a == b == none
    mu, sd = (math.log(rate[0]) + math.log(rate[1])) / 2, math.log(rate[1] / rate[0]) / (2 * 1.645)
    wide = sd ** 2 + erosion.MATCH ** 2
    by_hand = {y: math.exp(-(math.log(loss) - mu - math.log(n / 1000)) ** 2 / (2 * wide)) for y, n in years.items()}
    assert a[-7000] / a[-2500] == pytest.approx(by_hand[-7000] / by_hand[-2500], rel=0.04)
    young = erosion.run({"rate": list(rate), "starts": [{"year": -7000}, {"year": -2500}], "measured_mm": [900, 900]})["starts"]
    assert young[0]["fit"] > young[1]["fit"]  # and it can lean the other way
    small = erosion.run({"rate": list(rate), "starts": [{"year": -7000}, {"year": -2500}], "measured_mm": [150, 150]})["starts"]
    assert small[1]["fit"] > small[0]["fit"]


def test_the_sphinx_text_carries_the_models_own_figures():
    p = erosion.load().presets["sphinx"]
    assert erosion.example_findings(p) == {"can_settle": p["can_settle"], "cannot_settle": p["cannot_settle"]}
    said = " ".join(p["cannot_settle"])
    assert "0.82, 1.2 and 2.0 times" in said and "No loss has been measured" in said and "karst" not in said.replace("(karst)", "")
    q = {k: p[k] for k in ("rate_class", "region", "process", "exposure", "starts")}
    fit = {s["year"]: s["fit"] for s in erosion.run({**q, "measured_mm": [1000, 1000], "end_year": -1400})["starts"]}
    assert f"about {round(fit[-7000] / fit[-2500])} times" in p["can_settle"][2] and "10 to 55" not in " ".join(p["can_settle"])


@pytest.mark.parametrize("bad, words", [
    ({"exposure": [{"from": -3000, "to": 2000, "low": 0.8, "high": 0.2}]}, "lowest share"), ({"rain": [{"from": -3000, "to": 2000, "low": 300, "typical": 100, "high": 50}]}, "in that order"),
    ({"measured_mm": [500, 100]}, "lower one first"), ({"rate_class": None, "rate": [9, 2]}, "lower one first"), ({"rain": [{"from": 0, "to": 2000, "low": 1, "typical": 1, "high": 99999}]}, "20,000"),
    ({"end_year": 3000}, "2026"), ({"starts": [{"year": -10 ** 7}]}, "100,000"), ({"runoff": 0}, "gathered from uphill"), ({"buried_share": 5}, "100%"), ({"measured_mm": [0, 5]}, "above 0"), ({"starts": []}, "starting date"),
])
def test_a_refusal_is_in_plain_words(client, bad, words):
    r = client.post("/api/erosion", json={"rate_class": "sandstone", "starts": [{"year": 0}], **bad})
    detail = r.json()["detail"]
    said = detail if isinstance(detail, str) else " ".join(x["msg"] for x in detail)
    assert r.status_code == 422 and words in said and "Input should" not in said, said


def test_no_dismissive_words_ship():
    for path in PHYSICAL.glob("*.json"):
        text = path.read_text(encoding="utf-8").lower()
        for word in ("debunk", "pseudo", "crackpot", "fringe", "so-called"):
            assert word not in text, (path.name, word)


def test_measurements_over_the_web(client):
    r = client.get("/api/measurements").json()
    assert r["places"][0]["maps"] and len(r["places"]) > 80 and "cymatic" in r["about"]
    k = client.get("/api/measurements/great-pyramid-of-khufu").json()
    assert k["site"]["site_id"] == "SITE-Q37200" and len(k["maps"]) == 2 and k["untested"]
    assert client.get("/api/measurements/nowhere").status_code == 404
    p = client.get("/api/sites/SITE-Q39671/physical").json()
    assert p["measured"]["id"] == "stonehenge" and any(not s["form"] for s in p["scans"]) and any(s["form"] for s in p["scans"])
