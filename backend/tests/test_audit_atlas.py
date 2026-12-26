"""Audit fixes for the atlas: updates that keep what people added, names in any script, matching, files, refreshes, subjects."""
import copy
import json
import re
from pathlib import Path

import httpx
import pytest

from app import search, sites
from app import site_sources as src
from app.db import init_db, make_engine, make_session_factory
from app.models import Site, SiteImport

SHIPPED = json.loads((sites.SEED_DIR / "curated.json").read_text(encoding="utf-8"))


def fresh_session():
    engine = make_engine("sqlite://")
    init_db(engine)
    return make_session_factory(engine)()


@pytest.fixture
def s():
    session = fresh_session()
    yield session
    session.close()


def rec(origin, rid, name, lat, lon, kinds=("dolmen",), **more):
    ns = {"wikidata": "wd", "osm": "osm", "file": "file"}[origin]
    return {"name": name, "lat": lat, "lon": lon, "kinds": list(kinds), "keys": [f"{ns}:{rid}"],
            "source": {"origin": origin, "record": rid}, **more}


# ---------------------------------------------------------------- A1, A2: a new researched list on an existing database
STONEHENGE = "wd:Q39671"


def research(qid="Q39671", **over):
    r = copy.deepcopy(next(r for r in SHIPPED["records"] if r["keys"] == [f"wd:{qid}"]))
    return {**r, **over}


def seed_folder(monkeypatch, tmp_path, records, history=None):
    """A folder of shipped files as an update brings it: the new list, and the older versions of what changed in it."""
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "curated.json").write_text(json.dumps({"fetched": "2026-12-25", "records": records}), encoding="utf-8")
    if history is not None:
        (tmp_path / "curated_history.json").write_text(json.dumps({"records": history}), encoding="utf-8")
    monkeypatch.setattr(sites, "SEED_DIR", tmp_path)


def test_new_research_reaches_an_old_database_and_keeps_what_people_added(s, monkeypatch, tmp_path):
    old = [research(), research("Q202563"), research("Q1869414")]  # Stonehenge, Loughcrew, Long Meg
    seed_folder(monkeypatch, tmp_path / "v1", old)
    sites.seed_sites(s, "curated")
    st = s.get(Site, "SITE-Q39671")
    research_axes = len(st.orientations)
    sites.add_to_site(s, st, {"orientations": [{"feature": "my axis", "azimuth_deg": 12.3}], "notes": "My note.",
                              "alternative_dates": [{"from": "9000 BC", "proposed_by": "me"}],
                              "alternative_readings": [{"summary": "My reading."}], "status": "contested_interpretation",
                              "found_at": {"place": "Salisbury Plain"}, "material": "my material", "added_by": "sam"})
    # The same site added again by a skill, by its identifier: these entries carry no mark of who added them.
    sites.add_site(s, {"name": "Stonehenge", "lat": 51.1789, "lon": -1.8262, "kinds": ["stone_circle"], "keys": [STONEHENGE],
                       "alternative_dates": [{"from": "7000 BC", "proposed_by": "a skill"}], "notes": "Skill note."}, "skill")

    new = copy.deepcopy(old)
    new[0].update(name="Stonehenge (corrected)", lat=51.5, lon=-1.9, country="Elsewhere", notes="New research note.",
                  status="contested_date", mainstream_date={"from": "3100 BC", "to": "2000 BC", "basis": "corrected"},
                  alternative_dates=[{"from": "8000 BC", "basis": "new research"}],
                  orientations=[{**new[0]["orientations"][0], "azimuth_deg": 51.0}])
    new[1].update(lat=53.74469, lon=-7.11248)
    new[2].update(mainstream_date={"from": "3340 BC", "to": "3100 BC", "basis": "charcoal"})
    seed_folder(monkeypatch, tmp_path / "v2", new, history=old)
    sites.seed_sites(s, "curated")
    s.expire_all()

    st = s.get(Site, "SITE-Q39671")
    assert (st.name, st.lat, st.lon, st.country) == ("Stonehenge (corrected)", 51.5, -1.9, "Elsewhere")
    assert "Stonehenge" in st.alt_names  # still found by its old name
    assert st.mainstream_date["from"] == "3100 BC" and st.date_from == -3099
    axes = [(o["feature"], o["azimuth_deg"]) for o in st.orientations]
    assert ("my axis", 12.3) in axes and any(a == 51.0 for _, a in axes)
    assert len(axes) == 2 and research_axes >= 1  # the old research's axes gave way to the new ones
    assert {d["from"] for d in st.alternative_dates} == {"8000 BC", "9000 BC", "7000 BC"}
    assert [r["summary"] for r in st.alternative_readings][-1] == "My reading."
    assert st.notes == "New research note.\n\nMy note.\n\nSkill note."
    assert st.status == "contested_interpretation" and st.found_at["place"] == "Salisbury Plain" and st.material == "my material"
    assert (s.get(Site, "SITE-Q202563").lat, s.get(Site, "SITE-Q202563").lon) == (53.74469, -7.11248)
    assert s.get(Site, "SITE-Q1869414").date_from == -3339

    before = sites.detail(st)
    sites.merge(s, new, "again", origin="curated")  # merging the same list again changes nothing
    s.expire_all()
    after = sites.detail(s.get(Site, "SITE-Q39671"))
    assert {k: v for k, v in after.items() if k not in ("updated_at", "sources")} == \
        {k: v for k, v in before.items() if k not in ("updated_at", "sources")}


def test_this_release_corrects_a_database_seeded_by_the_last_one(s, monkeypatch, tmp_path):
    here = sites.SEED_DIR
    changed = json.loads((here / "curated_history.json").read_text(encoding="utf-8"))["records"]
    earlier = {r["keys"][0]: r for r in reversed(changed) if sites.normalise(r, "curated")["keys"]}  # the list as it first shipped
    seed_folder(monkeypatch, tmp_path / "old", [earlier.get(r["keys"][0], r) for r in SHIPPED["records"]])
    sites.seed_sites(s, "curated")
    ids = [k.site_id for k in s.query(sites.SiteKey).filter(sites.SiteKey.key.in_(earlier))]
    assert len(ids) == len(earlier) >= 8
    for sid in ids:
        sites.add_to_site(s, s.get(Site, sid), {"notes": "Mine.", "orientations": [{"feature": "my axis", "azimuth_deg": 77}],
                                                "alternative_dates": [{"from": "8000 BC", "proposed_by": "me"}], "added_by": "sam"})
    total = s.query(Site).count()
    monkeypatch.setattr(sites, "SEED_DIR", here)
    sites.seed_sites(s, "curated")
    s.expire_all()
    assert s.query(Site).count() == total
    now = {r["keys"][0]: sites.normalise(r, "curated") for r in SHIPPED["records"]}
    for k in s.query(sites.SiteKey).filter(sites.SiteKey.key.in_(earlier)):
        x, r = s.get(Site, k.site_id), now[k.key]
        assert (x.lat, x.lon, x.mainstream_date) == (r["lat"], r["lon"], r["mainstream_date"]), x.name
        assert x.notes == f"{r['notes']}\n\nMine." and x.orientations[-1]["azimuth_deg"] == 77 and x.alternative_dates[-1]["from"] == "8000 BC"
        assert len(x.orientations) == len(r["orientations"]) + 1 and len(x.alternative_dates) == len(r["alternative_dates"]) + 1


def test_a_researched_object_without_a_usable_key_is_updated_too(s, monkeypatch, tmp_path):
    name = "Flood Tablet (Epic of Gilgamesh, Tablet XI)"
    now = next(r for r in SHIPPED["records"] if r["name"] == name)
    old = copy.deepcopy(now)
    old["alternative_readings"][0]["summary"] = "As first shipped, with a rebuttal inside."
    seed_folder(monkeypatch, tmp_path / "v1", [old])
    sites.seed_sites(s, "curated")
    x = s.query(Site).filter_by(name=name).one()
    sites.add_to_site(s, x, {"alternative_readings": [{"summary": "My own reading.", "proposed_by": "me"}], "added_by": "sam"})
    seed_folder(monkeypatch, tmp_path / "v2", [now], history=[old])
    sites.seed_sites(s, "curated")
    s.expire_all()
    said = [a["summary"] for a in s.query(Site).filter_by(name=name).one().alternative_readings]
    assert now["alternative_readings"][0]["summary"] in said and "My own reading." in said
    assert "As first shipped, with a rebuttal inside." not in said


def test_a_date_and_reading_people_filled_in_move_beside_newly_researched_ones(s, monkeypatch, tmp_path):
    old = research(mainstream_date=None, mainstream_reading=None, alternative_dates=[])
    seed_folder(monkeypatch, tmp_path / "v1", [old])
    sites.seed_sites(s, "curated")
    sites.add_to_site(s, s.get(Site, "SITE-Q39671"), {"mainstream_date": {"from": "2900 BC", "basis": "my count"},
                                                      "mainstream_reading": {"summary": "A meeting place."}, "added_by": "sam"})
    sites.merge(s, [old], "again", origin="curated")
    s.expire_all()
    st = s.get(Site, "SITE-Q39671")
    assert st.mainstream_date["from"] == "2900 BC" and st.mainstream_reading["summary"] == "A meeting place."  # research has none
    new = {**old, "mainstream_date": {"from": "3000 BC"}, "mainstream_reading": {"summary": "A temple."}}
    seed_folder(monkeypatch, tmp_path / "v2", [new], history=[old])
    sites.seed_sites(s, "curated")
    s.expire_all()
    st = s.get(Site, "SITE-Q39671")
    assert st.mainstream_date["from"] == "3000 BC" and st.mainstream_reading["summary"] == "A temple."
    assert st.alternative_dates[0]["from"] == "2900 BC" and st.alternative_dates[0]["basis"] == "my count"
    assert st.alternative_dates[0]["added_by"] and st.alternative_readings[0]["summary"] == "A meeting place."


@pytest.mark.parametrize("status", ["reported", "recorded", "contested_date"])
def test_a_status_someone_set_on_a_researched_site_outlasts_an_update(s, monkeypatch, tmp_path, status):
    sites.merge(s, [research()], "a", origin="curated")
    sites.add_to_site(s, s.get(Site, "SITE-Q39671"), {"status": status, "added_by": "sam"})
    seed_folder(monkeypatch, tmp_path / "v2", [research(lat=51.5)], history=[research()])
    sites.seed_sites(s, "curated")
    s.expire_all()
    st = s.get(Site, "SITE-Q39671")
    assert st.status == status and st.lat == 51.5


@pytest.mark.parametrize("origin", ["user", "file"])
def test_an_imported_or_reported_site_takes_the_status_of_new_research(s, origin):
    sites.merge(s, [{"name": "Stonehenge", "lat": 51.1789, "lon": -1.8262, "kinds": ["stone_circle"], "keys": [STONEHENGE],
                     "source": {"origin": origin, "record": "r"}}], "a", origin=origin)
    assert s.get(Site, "SITE-Q39671").status in ("reported", "recorded")
    sites.merge(s, [research()], "b", origin="curated")
    assert s.get(Site, "SITE-Q39671").status == research()["status"]


def test_research_withdraws_its_own_entries_when_nobody_added_any(s):
    sites.merge(s, [research(alternative_dates=[{"from": "8000 BC"}])], "a", origin="curated")
    sites.merge(s, [research(alternative_dates=[], notes="Short.")], "b", origin="curated")
    st = s.get(Site, "SITE-Q39671")
    assert st.alternative_dates == [] and st.notes == "Short."


def test_a_refresh_moves_and_renames_a_place_its_own_record_put_there(s):
    sites.merge(s, [rec("wikidata", "Q30", "Old name", 10, 10, country="Chad")], "a", origin="wikidata")
    sites.merge(s, [rec("osm", "n1", "Old name", 10.001, 10)], "b", origin="osm")  # joins it, but doesn't move it
    sites.merge(s, [rec("wikidata", "Q30", "Better name", 11, 11, country="Niger")], "c", origin="wikidata")
    x = s.query(Site).one()
    assert (x.name, x.lat, x.lon, x.country) == ("Better name", 11, 11, "Niger") and "Old name" in x.alt_names


def test_a_country_is_withheld_only_when_a_person_gave_it(s):
    sites.merge(s, [rec("wikidata", "Q1", "One of Testing", 10, 10, country="Chad"), rec("wikidata", "Q2", "Two of Testing", 20, 20)], "a", origin="wikidata")
    sites.add_to_site(s, s.get(Site, "SITE-Q1"), {"notes": "Mine."})
    for q in ("Q1", "Q2"):  # a file fills in the country that Wikidata lacked, and finds the other one there already
        sites.merge(s, [{**rec("file", f"f{q}", "", 10, 10, country="Mali"), "keys": [f"wd:{q}"]}], "f", origin="file")
    sites.merge(s, [rec("wikidata", "Q1", "One of Testing", 10, 10, country="Niger"), rec("wikidata", "Q2", "Two of Testing", 20, 20, country="Niger")],
                "b", origin="wikidata")
    assert (s.get(Site, "SITE-Q1").country, s.get(Site, "SITE-Q2").country) == ("Niger", "Mali")


def test_a_database_from_the_last_release_gets_corrected_countries(s):
    """Its additions don't say what they filled in; the countries that release shipped wrong are known, others are left alone."""
    sites.merge(s, [rec("wikidata", "Q2721637", "Hylligrava", 59.63, 11.06, country="Sweden"),
                    rec("wikidata", "Q7618897", "Fan Lau", 22.2, 113.8, country="People's Republic of China"),
                    rec("wikidata", "Q109312766", "Guilliguy", 48.55, -4.7)], "a", origin="wikidata")
    for x in s.query(Site).all():
        sites.add_to_site(s, x, {"notes": "Mine."})
        x.sources = [{k: v for k, v in y.items() if k != "gave"} for y in x.sources]
        if x.name == "Guilliguy":
            x.country = "Brittany"
    s.commit()
    sites.merge(s, [rec("wikidata", "Q2721637", "Hylligrava", 59.63, 11.06, country="Norway"), rec("wikidata", "Q7618897", "Fan Lau", 22.2, 113.8, country="China"),
                    rec("wikidata", "Q109312766", "Guilliguy", 48.55, -4.7, country="France")], "b", origin="wikidata")
    assert {x.name: x.country for x in s.query(Site)} == {"Hylligrava": "Norway", "Fan Lau": "China", "Guilliguy": "Brittany"}


def test_only_the_record_that_gave_a_position_moves_it(s):
    r1 = {**rec("osm", "n1", "Ring of Testing", 10, 10), "keys": ["osm:n1", "wd:Q31"]}
    r2 = {**rec("osm", "n2", "Ring of Testing", 10.01, 10), "keys": ["osm:n2", "wd:Q31"]}
    sites.merge(s, [r1, r2], "a", origin="osm")
    sites.merge(s, [r1, r2], "b", origin="osm")
    assert s.query(Site).one().lat == 10


def test_every_changed_researched_record_ships_its_older_version():
    """The build keeps the old version of each record it changes; that is how an update tells research from additions."""
    history = json.loads((sites.SEED_DIR / "curated_history.json").read_text(encoding="utf-8"))["records"]
    now = {r["keys"][0]: r for r in SHIPPED["records"]}
    assert history and all(r["keys"][0] in now and r != now[r["keys"][0]] for r in history)


def test_the_build_keeps_older_versions_of_changed_records(monkeypatch, tmp_path):
    from scripts import build_site_seed as build

    monkeypatch.setattr(build, "SEED_DIR", tmp_path)
    a, b = {"name": "A", "keys": ["wd:Q1"], "lat": 1.0}, {"name": "B", "keys": ["wd:Q2"], "lat": 2.0}
    build.write_curated([a, b], fetched="2026-01-01")
    assert json.loads((tmp_path / "curated_history.json").read_text())["records"] == []
    build.write_curated([{**a, "lat": 1.5}, b], fetched="2026-01-02")
    build.write_curated([{**a, "lat": 1.6}, b], fetched="2026-01-03")
    build.write_curated([{**a, "lat": 1.6}, b], fetched="2026-01-04")
    assert [r["lat"] for r in json.loads((tmp_path / "curated_history.json").read_text())["records"]] == [1.0, 1.5]


# ---------------------------------------------------------------- A3: names in any script
def test_fold_keeps_every_letter():
    f = sites.fold
    assert f("Großsteingrab") == f("GROSSSTEINGRAB") == f("Grossteingrab") == "grossteingrab" and sites.is_generic("Großsteingrab 2")
    assert f("Hjarnø") == "hjarno" and f("Łódź Æbelø Œuvre") == "lodz aebelo oeuvre" and f("Þingvellir Đà Kırklareli") == "thingvellir da kirklareli"
    assert f("Ħaġar Qim") == "hagar qim" and f("Göbekli Tepe") == "gobekli tepe" and f("Haʻamonga ʻa Maui") == "haamonga a maui"
    assert f("무등리 입석") == "무등리 입석" and f("Дольмен «Слава»") == "дольмен слава"
    assert f("हिन्दी") == "हिन्दी" and f("Nuraghe Pizz’e Pranu") == f("Nuraghe Pizz'e Pranu") == "nuraghe pizz e pranu"
    assert f("  Site_12, (B) ") == "site 12 b" and f(None) == "" and f("***") == ""


@pytest.fixture
def named(s):
    sites.merge(s, [rec("wikidata", "Q1", "Großsteingrab Testfeld", 53, 10), rec("wikidata", "Q2", "Hjarnø", 55, 10),
                    rec("wikidata", "Q3", "무등리 입석", 37, 127), rec("wikidata", "Q4", "Дольмен Слава", 44, 38)], "a", origin="wikidata")
    return s


@pytest.mark.parametrize("q, want", [("Grosssteingrab", "Q1"), ("Grossteingrab", "Q1"), ("Großsteingrab", "Q1"), ("hjarno", "Q2"), ("무등리", "Q3"), ("дольмен", "Q4")])
def test_names_in_any_script_are_found(named, q, want):
    assert [x["site_id"] for x in sites.search(named, q=q)["sites"]] == [f"SITE-{want}"]
    assert search.search_all(named, q)["total"] == 1


def test_a_search_with_no_letters_finds_nothing(named):
    assert sites.search(named, q="***")["total"] == 0
    assert sites.search(named, q="  ")["total"] == sites.search(named)["total"] == 4


def test_names_in_other_scripts_match_and_stay_apart(named):
    r = sites.merge(named, [rec("osm", "n1", "무등리 입석", 37.001, 127), rec("osm", "n2", "전혀 다른 돌", 37.0001, 127)], "b", origin="osm")
    assert r["added"] == 1 and r["updated"] == 1
    assert sites.find_site(named, "무등리 입석")["site_id"] == "SITE-Q3"


def test_an_existing_database_gets_its_search_words_rebuilt_once(named):
    named.query(Site).filter_by(site_id="SITE-Q1").update({"search_text": "grosteingrab testfeld dolmen"})
    named.commit()
    sites.seed_sites(named, "none")
    named.expire_all()
    assert sites.search(named, q="grosssteingrab")["total"] == 1
    assert not any(r["source"].startswith("index:") for r in sites.imports(named))  # bookkeeping, not an import
    named.query(Site).filter_by(site_id="SITE-Q1").update({"search_text": "marker"})
    named.commit()
    sites.seed_sites(named, "none")
    named.expire_all()
    assert named.get(Site, "SITE-Q1").search_text == "marker"


def outside(papers=("W1",), errors=None, qid=None, wikipedia=True):
    return {"wikipedia": {"title": "T", "wikidata": qid} if wikipedia else None, "wikidata": {"qid": qid} if qid else None,
            "papers": [{"id": p} for p in papers], "books": [], "old_texts": [], "independent": [], "errors": errors or {}}


def test_a_subject_saved_under_the_old_spelling_rules_is_still_found(s):
    s.add(search.Subject(subject_id="SUBJ-hjarn-abc123", query="Hjarnø", title="Hjarnø", snapshot={}, new_items=[], notes=""))
    s.commit()
    assert search.find_subject(s, "hjarno").subject_id == "SUBJ-hjarn-abc123"
    assert search.save_subject(s, "Hjarnø", None, outside(), notes="n")["subject_id"] == "SUBJ-hjarn-abc123"
    assert search.find_subject(s, "Дольмен") is None
    a, b = search.save_subject(s, "Дольмен", None, outside()), search.save_subject(s, "무등리입석", None, outside())
    assert a["subject_id"] != b["subject_id"]


def test_subjects_with_the_same_name_but_different_wikidata_items_are_kept_apart(s):
    planet = search.save_subject(s, "Mercury", "Q308", outside())
    god = search.save_subject(s, "mercury", "Q1150", outside())
    assert planet["subject_id"] != god["subject_id"] and (planet["qid"], god["qid"]) == ("Q308", "Q1150")
    assert search.save_subject(s, "Mercury", "Q1150", outside())["subject_id"] == god["subject_id"]
    assert search.save_subject(s, "Mercury", None, outside())["subject_id"] == planet["subject_id"]
    assert search.find_subject(s, "MERCURY", "Q1150").subject_id == god["subject_id"]
    plain = search.save_subject(s, "Nabta", None, outside())
    assert plain["qid"] is None and search.save_subject(s, "Nabta", "Q5", outside())["subject_id"] == plain["subject_id"]
    assert search.find_subject(s, "nabta").qid == "Q5"


# ---------------------------------------------------------------- A4, A13: which records are the same monument
@pytest.mark.parametrize("a, b, same", [
    ("Koxtaran 3", "Koxtaran 2", False), ("Menga dolmen north", "Menga dolmen south", False), ("Carnac Kerzerho II", "Carnac Kerzerho III", False),
    ("Tomb of Testing B", "Tomb of Testing C", False), ("Koxtaran II", "Koxtaran 2", True), ("Menga dolmen north", "Dolmen Menga north", True),
    ("Dolmen de Menga", "Menga dolmen", True)])
def test_numbers_and_compass_words_tell_monuments_apart(s, a, b, same):
    sites.merge(s, [rec("wikidata", "Q10", a, 42.0, -1.0)], "a", origin="wikidata")
    assert sites.merge(s, [rec("osm", "n10", b, 42.002, -1.0)], "b", origin="osm")["added"] == (0 if same else 1)


def test_numbered_stones_with_plain_names_stay_apart(s):
    sites.merge(s, [rec("wikidata", "Q10", "Menhir 1", 42.0, -1.0, ("menhir",))], "a", origin="wikidata")
    assert sites.merge(s, [rec("osm", "n1", "Menhir 2", 42.00005, -1.0, ("menhir",))], "b", origin="osm")["added"] == 1
    assert sites.merge(s, [rec("file", "f1", "Menhir 7", 43.0, -1.0, ("menhir",))], "c", origin="file")["added"] == 1
    assert sites.is_generic("Menhir 7") and not sites.is_generic("Menhir Koxtaran 7")


def test_two_records_of_one_database_never_share_a_site(s):
    sites.merge(s, [rec("wikidata", "Q20", "Carrig Testing", 52.0, -8.0)], "a", origin="wikidata")
    r = sites.merge(s, [rec("osm", "n20", "Carrig Testing", 52.001, -8.0), rec("osm", "n21", "Carrig Testing", 52.01, -8.0)], "b", origin="osm")
    assert r["added"] == 1 and r["updated"] == 1


@pytest.mark.parametrize("lat, lon, lon2", [(-17.0, 179.999, -179.999), (70.0, 25.019, 25.0601), (85.0, 10.0, 10.2)])
def test_the_same_name_nearby_matches_across_the_date_line_and_far_north(s, lat, lon, lon2):
    sites.merge(s, [rec("wikidata", "Q1", "Ring of Testing", lat, lon)], "a", origin="wikidata")
    assert sites.distance_m(lat, lon, lat, lon2) < 2000
    assert sites.merge(s, [rec("osm", "n1", "Ring of Testing", lat, lon2)], "b", origin="osm")["added"] == 0


# ---------------------------------------------------------------- A5, A11, API-5: filters and dates
def test_a_country_filter_takes_in_its_parts(s):
    sites.merge(s, [rec("wikidata", "Q1", "One", 51, -1, country="United Kingdom"), rec("wikidata", "Q2", "Two", 57, -4, country="United Kingdom (Scotland)"),
                    rec("wikidata", "Q3", "Three", 47, 2, country="France")], "a", origin="wikidata")
    assert sites.search(s, country="United Kingdom")["total"] == 2
    assert [x["site_id"] for x in sites.search(s, country="United Kingdom (Scotland)")["sites"]] == ["SITE-Q2"]
    assert sites.search(s, country="United%")["total"] == 0
    assert sites.facets(s)["countries"] == [{"name": "United Kingdom", "sites": 2}, {"name": "France", "sites": 1}]


def test_date_filters_take_in_records_with_a_single_date(s):
    d = lambda a, b: {"mainstream_date": {"from": a, "to": b}}  # noqa: E731
    sites.merge(s, [rec("wikidata", "Q1", "Start only", 1, 1, **d("2500 BC", None)), rec("wikidata", "Q2", "End only", 2, 2, **d(None, "1000 BC")),
                    rec("wikidata", "Q3", "Both", 3, 3, **d("3200 BC", "2900 BC")), rec("wikidata", "Q4", "Undated", 4, 4)], "a", origin="wikidata")
    names = lambda **f: {x["name"] for x in sites.search(s, **f)["sites"]}  # noqa: E731
    assert names(date_from=-2600) == {"Start only", "End only"} and names(date_to=-2000) == {"Start only", "Both"}
    assert names(date_from=-2600, date_to=-2000) == {"Start only"}


@pytest.mark.parametrize("bad", ["12.000 BP", "12.000.000 BP", "1.2.3 BP", "12.000 BC", "9.500 years ago", "9" * 400 + " BC", 1e300,
                                 float("nan"), float("inf"), 10 ** 30, "30 billion years ago"],
                         ids=range(11))
def test_dates_the_app_cannot_be_sure_of_are_refused(bad):
    assert sites.year_value(bad) is None
    with pytest.raises(sites.SiteError):
        sites._date({"from": bad})


def test_dates_that_worked_still_read_the_same():
    want = {"12,000 BP": -10050, "3200 BC": -3199, "AD 600": 600, "66 million years ago": 1950 - 66_000_000, "4.5 billion years ago": -4_499_998_050,
            "12.5 thousand years ago": -10550, "1.234 million years ago": -1232050, "c. 15 BC": -14, -3199: -3199, 1950.4: 1950}
    assert {k: sites.year_value(k) for k in want} == want
    with pytest.raises(sites.SiteError, match="12,000 BP"):
        sites._date({"from": "12.000 BP"})


# ---------------------------------------------------------------- A6, A7, SEC-5, SEC-6, API-8: files
def kml(*coords):
    return "<kml>" + "".join(f"<Placemark><name>P{i}</name><Point><coordinates>{c}</coordinates></Point></Placemark>"
                             for i, c in enumerate(coords)) + "</kml>"


def test_one_odd_value_does_not_reject_the_file():
    a, b, c = src.parse_file("a.kml", kml("-1.8,51.1,0", "-1.8, 51.1, 0", "west,north"))
    assert (a["lat"], a["lon"]) == (b["lat"], b["lon"]) == (51.1, -1.8) and c["lat"] is None  # counted as skipped by the merge
    good = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [2, 48]}, "properties": {"name": "G"}}
    out = src.parse_file("a.geojson", json.dumps({"type": "FeatureCollection", "features": ["odd", [1], None, {**good, "properties": [1]}, good]}))
    assert [r["name"] for r in out] == ["", "G"] and all(r["lat"] == 48 for r in out)


@pytest.mark.parametrize("name, text", [("a.geojson", "[]"), ("a.geojson", "[1]"), ("a.geojson", '{"type":"FeatureCollection","features":5}'),
                                        ("a.json", "[" * 200_000), ("a.csv", "name,lat,lon\n" + "x" * 140_000 + ",1,1\n")], ids=range(5))
def test_unreadable_files_are_refused_with_a_reason(name, text):
    with pytest.raises((src.FetchError, ValueError)) as e:
        src.parse_file(name, text)
    assert str(e.value)


def test_markup_in_a_kml_description_is_stripped_in_linear_time():
    import time

    t = time.perf_counter()
    r = src.parse_file("a.kml", "<kml><Placemark><name>P</name><description><![CDATA[<b>Tall</b> stone " + "<" * 60_000
                       + "]]></description><Point><coordinates>1,2</coordinates></Point></Placemark></kml>")
    assert r[0]["notes"].startswith("Tall") and time.perf_counter() - t < 2


def test_a_wrong_azimuth_skips_its_record_only(s):
    r = sites.merge(s, [{"name": "A", "lat": 1, "lon": 1, "orientations": [{"azimuth_deg": "north"}]},
                        {"name": "B", "lat": 2, "lon": 2, "orientations": [{"azimuth_deg": 5, "horizon_altitude_deg": "high"}]},
                        {"name": "C", "lat": 3, "lon": 3, "orientations": [{"azimuth_deg": "133"}]}], "x", origin="user")
    assert r["added"] == 1 and "2 records skipped" in r["error"]


def test_a_files_axes_and_dates_are_kept(s):
    text = ("name,lat,lon,type,azimuth,date_from,date_to\nAxis stone,44,2,menhir,133,3200 BC,2900 BC\n"
            "Vague stone,45,2,menhir,E-W,Neolithic,\nSurveyed stone,46,2,menhir,,2019-05-01,\n")
    sites.merge(s, src.parse_file("survey.csv", text), "file:survey.csv", origin="file")
    by = {x.name: x for x in s.query(Site)}
    a = by["Axis stone"]
    assert a.orientations[0]["azimuth_deg"] == 133 and a.orientation_count == 1 and (a.date_from, a.date_to) == (-3199, -2899)
    assert "survey.csv" in a.mainstream_date["basis"]
    v = by["Vague stone"]
    assert v.mainstream_date is None and not v.orientations and "Neolithic" in v.notes and "E-W" in v.notes  # said, not dropped
    assert by["Surveyed stone"].mainstream_date is None and "2019-05-01" in by["Surveyed stone"].notes


def test_file_kinds_are_whole_words():
    k = src._kind_from
    assert k("cistern") == ["other"] and k("plantation") == ["other"] and k("stage") == ["other"]
    assert k("Dolmens") == ["dolmen"] and k("Stone circle (ruined)") == ["stone_circle"] and k("cist grave") == ["cist"] and k("anta") == ["dolmen"]
    assert k("Megalithgrab") == ["megalith"] and k("passage tomb") == ["passage_tomb"] and k("") == []


def test_only_megalithic_kinds_are_marked_megalithic(s):
    rows = src.parse_file("a.csv", "name,lat,lon,type\nA,1,1,dolmen\nB,2,2,cistern\nC,3,3,\nD,4,4,rock art\nE,5,5,megalithic wall\n")
    sites.merge(s, rows, "f", origin="file")
    assert {x.name: x.megalithic for x in s.query(Site)} == {"A": True, "B": False, "C": True, "D": False, "E": True}


def test_a_file_row_does_not_turn_an_object_into_a_megalith(s):
    sites.merge(s, [{"name": "Rosetta Stone", "category": "object", "kinds": ["inscription"], "keys": ["wd:Q48584"],
                     "source": {"origin": "wikidata", "record": "Q48584"}}], "a", origin="wikidata")
    sites.merge(s, src.parse_file("a.csv", "name,lat,lon,wikidata\nRosetta Stone,31.4,30.4,Q48584\n"), "f", origin="file")
    x = s.query(Site).one()
    assert x.megalithic is False and x.kinds == ["inscription"]


def test_decimal_commas_empty_positions_and_the_date_line():
    r = src.parse_file("a.csv", "name;lat;lon\nA;47,5700;-2,95\n")[0]
    assert (r["lat"], r["lon"]) == (47.57, -2.95)
    r = src.parse_file("a.csv", "\ufeffname,lat,lon\nB,1,2\n")[0]
    assert r["name"] == "B"
    feat = lambda geom, **p: json.dumps({"type": "Feature", "geometry": geom, "properties": p})  # noqa: E731
    r = src.parse_file("a.geojson", feat({"type": "Point", "coordinates": [10.5, 40.5]}, name="C", lat=None, lon=None))[0]
    assert (r["lat"], r["lon"]) == (40.5, 10.5)
    ring = [[179.9, -17], [-179.9, -17], [-179.9, -16.8], [179.9, -16.8]]
    r = src.parse_file("a.geojson", feat({"type": "Polygon", "coordinates": [ring]}, name="D"))[0]
    assert abs(abs(r["lon"]) - 180) < 0.01 and abs(r["lat"] + 16.9) < 0.01


# ---------------------------------------------------------------- A8, A16: what Wikidata gets wrong
def test_objects_pinned_at_a_museum_are_mapped_where_they_were_found():
    base = [{"item": q, "label": n, "cl": "archaeological artefact"} for q, n in [("Q1", "Venus of Testing"), ("Q2", "Local jar"), ("Q737992", "Frome Hoard")]]
    out = {r["name"]: r for r in src.assemble_wikidata_objects(
        base, coord=[{"item": "Q1", "c": "Point(2.3 48.8)"}, {"item": "Q2", "c": "Point(10 45)"}, {"item": "Q737992", "c": "Point(-2.282 51.228)"}],
        found=[{"item": "Q1", "pl": "Milos", "pc": "Point(24.4 36.7)"}, {"item": "Q2", "pl": "Near", "pc": "Point(10.1 45)"},
               {"item": "Q737992", "pl": "Somerset", "pc": "Point(-3 51.3)"}])}
    assert (out["Venus of Testing"]["lat"], out["Venus of Testing"]["lon"]) == (36.7, 24.4)
    assert out["Local jar"]["lon"] == 10 and out["Frome Hoard"]["lon"] == -2.282  # its find place is only a county


def test_finds_known_only_by_region_are_mapped_at_the_real_place():
    out = src.assemble_wikidata_objects([{"item": "Q590286", "label": "Kingittorsuaq Runestone", "cl": "runestone"}],
                                        coord=[{"item": "Q590286", "c": "Point(12.575067 55.675)"}],
                                        found=[{"item": "Q590286", "pl": "Qaasuitsup", "pc": "Point(-57 76)"}])
    assert (out[0]["lat"], out[0]["lon"]) == (72.96528, -56.2125)  # its island, not the middle of the district or Copenhagen
    shipped = {r["keys"][0]: r for r in json.loads((sites.SEED_DIR / "wikidata_objects.json").read_text(encoding="utf-8"))["records"]}
    want = {"Q590286": (72.96528, -56.2125), "Q3514747": (20.4845, 106.0708), "Q5483226": (37.96, 23.69), "Q151952": (36.738, 24.421)}
    assert {q: (shipped[f"wd:{q}"]["lat"], shipped[f"wd:{q}"]["lon"]) for q in want} == want


def test_wrong_countries_and_category_pages_are_put_right():
    r = lambda q, n, k=None: ({"item": q, "coord": "Point(1 50)", "label": n}, {"item": q, "country": k})  # noqa: E731
    rows = [r("Q134442866", "Anta de Estanque", "Spain"), r("Q109312766", "Dolmen of Guilliguy"), r("Q5", "Ring", "People's Republic of China"),
            r("Q6", "Category:Dolmen de Port Louit", "France")]
    out = src.assemble_wikidata([a for a, _ in rows], [], [b for _, b in rows if b["country"]], [], [], [], [], [])
    assert {x["name"]: x["country"] for x in out} == {"Anta de Estanque": "Portugal", "Dolmen of Guilliguy": "France", "Ring": "China"}


def test_shipped_lists_follow_those_rules():
    load = lambda n: json.loads((sites.SEED_DIR / n).read_text(encoding="utf-8"))["records"]  # noqa: E731
    megaliths, objects = load("wikidata_megalithic.json"), load("wikidata_objects.json")
    assert not any(r.get("name", "").startswith("Category:") for r in megaliths)
    by = {r["keys"][0]: r for r in megaliths + objects}
    assert by["wd:Q134442866"]["country"] == "Portugal" and by["wd:Q51076008"]["country"] == "United Kingdom"
    venus = by["wd:Q151952"]
    assert sites.distance_m(venus["lat"], venus["lon"], venus["found_at"]["lat"], venus["found_at"]["lon"]) < 10_000  # Milos, not the Louvre
    assert not {r.get("country") for r in objects} & set(src.COUNTRY_NAMES)


def test_a_category_page_leaves_an_old_database_unless_someone_added_to_it(s):
    from app.models import Analysis

    pages = [rec("wikidata", f"Q{i}", f"Category:Dolmen {n}", 40 + i, 1) for i, n in enumerate(["bare", "noted", "analysed", "linked"], 1)]
    sites.merge(s, pages + [rec("wikidata", "Q9", "Dolmen de Port Louit", 50, 1)], "a", origin="wikidata")
    sites.add_to_site(s, s.get(Site, "SITE-Q2"), {"notes": "Mine."})
    s.add(Analysis(skill="symbols", title="t", site_id="SITE-Q3", report="r", payload={}))
    s.get(Site, "SITE-Q4").claim_ids = ["CLM-1"]
    s.commit()
    sites.seed_sites(s, "none")
    assert {x.site_id for x in s.query(Site)} == {"SITE-Q2", "SITE-Q3", "SITE-Q4", "SITE-Q9"}
    assert "wd:Q1" not in {k.key for k in s.query(sites.SiteKey)}


def test_researched_corrections_are_in_the_built_list():
    by = {r["name"]: r for r in SHIPPED["records"]}
    want = {"Ishibutai Kofun": (34.46686, 135.82614), "Loughcrew (Cairn T)": (53.74469, -7.11248), "Su Nuraxi di Barumini": (39.70583, 8.99139),
            "Ballochroy standing stones": (55.71195, -5.61396), "Bouar megaliths": (5.9386, 15.5928), "Lejre ship setting": (55.61709, 11.96969),
            "Rego Grande (Calçoene megalithic observatory)": (2.62028, -51.01222)}
    assert {n: (by[n]["lat"], by[n]["lon"]) for n in want} == want
    assert by["Long Meg and Her Daughters"]["mainstream_date"]["from"] == "3340 BC"


# ---------------------------------------------------------------- C4: credit in exports
def test_exports_credit_each_source(s):
    sites.merge(s, [rec("wikidata", "Q1", "One", 1, 1)], "a", origin="wikidata")
    sites.merge(s, [{**rec("osm", "n1", "One", 1, 1), "keys": ["osm:n1", "wd:Q1"]}, rec("osm", "n2", "Two", 2, 2)], "b", origin="osm")
    rows = {r["name"]: r for r in sites.export_rows(s)}
    assert list(rows["One"])[-1] == "licence" and list(rows["One"])[0] == "site_id"
    for r in rows.values():
        assert "ODbL" in r["licence"] and "© OpenStreetMap contributors" in r["licence"] and "openstreetmap.org/copyright" in r["licence"]
    assert "CC0" in rows["One"]["licence"] and "CC0" not in rows["Two"]["licence"]
    assert "ODbL" in sites.EXPORT_ATTRIBUTION and "OpenStreetMap contributors" in sites.EXPORT_ATTRIBUTION


# ---------------------------------------------------------------- C5: a public database that says no
@pytest.fixture
def web(monkeypatch):
    """A made-up web: every request goes to `web.answer`, no wait is real, and requests and waits are counted."""
    class Web:
        def __init__(self):
            self.hosts, self.waits, self.answer = [], [], lambda req: httpx.Response(500)
            self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

        def _handle(self, req):
            self.hosts.append(req.url.host)
            return self.answer(req)
    w = Web()
    monkeypatch.setattr(src.time, "sleep", w.waits.append)
    return w


def test_rate_limited_requests_are_not_multiplied(web):
    web.answer = lambda req: httpx.Response(429, headers={"Retry-After": "600"})
    with pytest.raises(src.FetchError) as e:
        src.osm_records(client=web.client)
    assert len(web.hosts) == len(set(web.hosts)) == len(src.OVERPASS_ENDPOINTS) and e.value.retry_after == 600
    web.hosts.clear()
    with pytest.raises(src.FetchError):
        src.wikidata_records(client=web.client)
    assert len(web.hosts) == len(set(web.hosts)) == len(src.SPARQL_ENDPOINTS) and max(web.waits, default=0) < 600
    assert not any("kumi" in x for x in src.OVERPASS_ENDPOINTS)  # the same operator as private.coffee


def test_a_short_wait_that_is_asked_for_is_kept(web):
    web.answer = lambda req: httpx.Response(429, headers={"Retry-After": "7"}) if len(web.hosts) == 1 else httpx.Response(200, json={"elements": []})
    assert src.osm_records(bbox=(1, 1, 2, 2), client=web.client) == []
    assert len(web.hosts) == 2 and web.hosts[0] == web.hosts[1] and 7 in web.waits


def test_a_host_that_said_no_is_left_alone_for_the_rest_of_the_run(web):
    first = httpx.URL(src.OVERPASS_ENDPOINTS[0]).host
    web.answer = lambda req: httpx.Response(429, headers={"Retry-After": "600"}) if req.url.host == first else httpx.Response(200, json={"elements": []})
    src.osm_records(client=web.client)
    assert web.hosts.count(first) == 1 and len(web.hosts) == len(src.WORLD_TILES) + 1


def test_only_a_query_that_ran_too_long_is_split(web):
    web.answer = lambda req: httpx.Response(504)
    with pytest.raises(src.FetchError):
        src.osm_records(bbox=(0, 0, 8, 8), client=web.client)
    split = len(web.hosts)
    web.hosts.clear()
    web.answer = lambda req: httpx.Response(503)
    with pytest.raises(src.FetchError):
        src.osm_records(bbox=(0, 0, 8, 8), client=web.client)
    assert split > len(web.hosts) == 2 * len(src.OVERPASS_ENDPOINTS)


def test_a_failed_refresh_waits_a_day_before_the_next_try(s, monkeypatch):
    from datetime import timedelta

    def fail(*_a, **_k):
        raise src.FetchError("OpenStreetMap is down")
    monkeypatch.setattr(src, "osm_records", fail)
    monkeypatch.setattr(s, "close", lambda: None)
    assert sites.due_for_refresh(s, "osm", 7)
    with pytest.raises(src.FetchError):
        sites.refresh(lambda: s, "osm")
    assert not sites.due_for_refresh(s, "osm", 7) and sites.due_for_refresh(s, "wikidata", 7)
    run = s.query(SiteImport).filter_by(source="refresh:osm").one()
    assert run.status == "failed" and "down" in run.error and run.finished_at
    run.finished_at -= timedelta(hours=25)
    s.commit()
    assert sites.due_for_refresh(s, "osm", 7)
    run.params = {"retry_after": 3 * 86400}
    s.commit()
    assert not sites.due_for_refresh(s, "osm", 7)


# ---------------------------------------------------------------- C6, SEC-8: OpenAlex
def test_leads_use_the_key_and_send_and_show_no_address(web, monkeypatch):
    seen = []
    web.answer = lambda req: seen.append(req) or httpx.Response(200, json={"results": []})
    monkeypatch.setenv("OPENALEX_API_KEY", "k123")
    src.leads("me@example.org", client=web.client)
    assert seen and all(r.headers["Authorization"] == "Bearer k123" for r in seen) and not any("mailto" in str(r.url) for r in seen)
    monkeypatch.delenv("OPENALEX_API_KEY")
    web.answer = lambda req: seen.append(req) or httpx.Response(429)
    with pytest.raises(src.FetchError) as e:
        src.leads("me@example.org", client=web.client)
    assert "Authorization" not in seen[-1].headers and "429" in str(e.value) and "http" not in str(e.value).replace("HTTP", "")


# ---------------------------------------------------------------- A9, A10, OPS-2: watched subjects
def test_a_source_that_failed_when_saved_does_not_flood_the_next_check(s):
    saved = search.save_subject(s, "Nabta", None, outside(papers=(), errors={"papers": "HTTP 429"}))
    sub = s.get(search.Subject, saved["subject_id"])
    assert search.check_subject(s, sub, outside(papers=(), errors={"papers": "HTTP 429"}))["new_items"] == []
    assert search.check_subject(s, sub, outside(papers=("W1", "W2")))["new_items"] == []
    assert search.check_subject(s, sub, outside(papers=("W1", "W2", "W3")))["new_items"] == ["papers:W3"]


def test_a_check_made_offline_changes_nothing_and_is_tried_again_later(s):
    from datetime import timedelta

    sub = s.get(search.Subject, search.save_subject(s, "Nabta", None, outside())["subject_id"])
    search.check_subject(s, sub, outside(papers=("W1", "W2")))
    sub.checked_at = before = sub.checked_at - timedelta(days=10)
    s.commit()
    down = {k: "refused" for k in ("wikipedia", "papers", "books", "old_texts", "independent")}
    d = search.check_subject(s, sub, outside(papers=(), errors=down, wikipedia=False))
    assert d["new_items"] == ["papers:W2"] and sub.checked_at == before and d["snapshot"]["last_errors"] == down
    assert search.due_subjects(s, 7) == []  # not again within the hour
    sub.snapshot = {**sub.snapshot, "tried_at": (search._now() - timedelta(hours=7)).isoformat()}
    s.commit()
    assert [x.subject_id for x in search.due_subjects(s, 7)] == [sub.subject_id]


def test_background_checks_keep_what_nobody_has_seen_yet(s):
    sub = s.get(search.Subject, search.save_subject(s, "Nabta", None, outside())["subject_id"])
    search.check_subject(s, sub, outside(papers=("W1", "W2")), keep_unseen=True)
    d = search.check_subject(s, sub, outside(papers=("W1", "W2", "W3")), keep_unseen=True)
    assert d["new_items"] == ["papers:W2", "papers:W3"]
    assert search.check_subject(s, sub, outside(papers=("W1", "W2", "W3")))["new_items"] == []  # a check someone asked for


def test_every_new_atlas_record_is_flagged_not_only_fifty(s):
    from datetime import timedelta

    many = lambda a, b: [rec("wikidata", f"Q{i}", f"Testfeld {i}", 10 + i / 10, 10) for i in range(a, b)]  # noqa: E731
    sites.merge(s, many(100, 170), "a", origin="wikidata")
    sub = s.get(search.Subject, search.save_subject(s, "Testfeld", None, outside())["subject_id"])
    assert search.check_subject(s, sub, outside())["new_items"] == []
    sites.merge(s, many(200, 320), "b", origin="wikidata")
    d = search.check_subject(s, sub, outside())
    assert d["new_count"] == 120 and len(d["snapshot"]["new_sites"]) == 50
    # A subject saved by an older version only noted 50 records: the rest are not new.
    sub.snapshot = {"seen": ["papers:W1"], "sites_seen": sub.snapshot["sites_seen"][:50]}
    sub.created_at = sub.created_at + timedelta(minutes=5)
    s.commit()
    assert search.check_subject(s, sub, outside())["new_items"] == []


# ---------------------------------------------------------------- OPS-6, OPS-15, DOC-4: the command line
def test_the_command_line_reads_the_env_file_and_writes_any_name(tmp_path):
    import os
    import subprocess
    import sys

    backend = sites.SEED_DIR.parents[1]
    db = tmp_path / "elsewhere.db"
    engine = make_engine(f"sqlite:///{db}")
    init_db(engine)
    with make_session_factory(engine)() as other:
        sites.merge(other, [rec("wikidata", "Q1", "Ġgantija 무등리", 36, 14)], "a", origin="wikidata")
    env = {k: v for k, v in os.environ.items() if not k.startswith("TD_")}
    env_file = tmp_path / ".env"
    env_file.write_text(f"TD_DATABASE_URL=sqlite:///{db}\n")
    code = ("import sys; from pathlib import Path; from scripts import sites as cli; cli.ENV_FILE = Path(sys.argv.pop(1)); cli.main()")
    run = lambda *a: subprocess.run([sys.executable, "-c", code, str(env_file), *a], cwd=tmp_path, capture_output=True,  # noqa: E731
                                    env={**env, "PYTHONPATH": str(backend), "PYTHONIOENCODING": "cp1252"})
    r = run("search", "ggantija")
    assert r.returncode == 0, r.stderr.decode()
    assert "Ġgantija" in r.stdout.decode("utf-8") and not (tmp_path / "truth_decoder.db").exists()
    (tmp_path / "x.csv").write_bytes("\ufeffname,lat,lon\nNew stone,1,1\n".encode())
    assert run("import-file", str(tmp_path / "x.csv")).returncode == 0
    with make_session_factory(engine)() as other:
        assert other.query(Site).filter_by(name="New stone").count() == 1


def test_the_command_line_reads_backend_env():
    from scripts import sites as cli

    assert cli.ENV_FILE == sites.SEED_DIR.parents[1] / ".env"


def test_an_alternative_entry_states_its_own_case():
    """Criticism belongs in the mainstream entry or the notes, never inside the alternative side's own words."""
    doubt = re.compile(r"supposed|alleged|supporting evidence offered|refuted|untenable|not accepted|reject|considered unreliable|pseudo|debunk|superseded|disputed by", re.I)
    records = json.loads((Path(__file__).resolve().parents[1] / "seed" / "sites" / "curated.json").read_text(encoding="utf-8"))
    records = records if isinstance(records, list) else next(v for v in records.values() if isinstance(v, list))
    found = [(r["name"], a["proposed_by"]) for r in records for key, field in (("alternative_dates", "basis"), ("alternative_readings", "summary"))
             for a in r.get(key) or [] if doubt.search(a.get(field) or "")]
    assert len(records) > 200 and found == []
