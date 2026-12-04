"""Site gazetteer: merging sources without duplicates, imports, the API, and what a site's axis faces."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import site_sources as src
from app import sites
from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app
from app.seed import load_gold, seed


@pytest.fixture
def s(gold):
    engine = make_engine("sqlite://")
    init_db(engine)
    session = make_session_factory(engine)()
    seed(session, gold)
    sites.seed_sites(session, "curated")
    yield session
    session.close()


@pytest.fixture
def client(tmp_path):
    settings = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake",
                                            "sites_seed": "curated", "sites_refresh_days": 0})
    with TestClient(create_app(settings=settings, llm=FakeLLM(), embedder=HashEmbedder())) as c:
        yield c


def wd(qid, name, lat, lon, kinds=("dolmen",), osm=()):
    return {"name": name, "lat": lat, "lon": lon, "kinds": list(kinds), "keys": [f"wd:{qid}"] + [f"osm:{o}" for o in osm],
            "external_ids": {"wikidata": qid, "osm": list(osm)}, "source": {"origin": "wikidata", "record": qid}}


def osm(oid, name, lat, lon, kinds=("menhir",), wikidata=None):
    keys = [f"osm:{oid}"] + ([f"wd:{wikidata}"] if wikidata else [])
    return {"name": name, "lat": lat, "lon": lon, "kinds": list(kinds), "keys": keys,
            "external_ids": {"osm": [oid], **({"wikidata": wikidata} if wikidata else {})}, "source": {"origin": "osm", "record": oid}}


def test_curated_list_loads_with_dates_rivals_and_axes(s):
    f = sites.facets(s)
    assert f["curated"] >= 130 and f["oriented"] >= 25
    st = s.get(sites.Site, "SITE-Q39671")  # Stonehenge
    assert st.curated and st.mainstream_date and st.orientation_count >= 1 and abs(st.lat - 51.1789) < 0.01
    contested = {x.name for x in s.query(sites.Site).filter(sites.Site.status == "contested_date")}
    assert "Gunung Padang" in contested
    assert s.get(sites.Site, "SITE-Q995511").status == "contested_origin"  # Yonaguni
    gp = sites.detail(s.get(sites.Site, "SITE-Q37200"))
    assert "ANOM-PYRAMID-SHAFTS" in gp["anomaly_ids"]
    sphinx = sites.detail(s.get(sites.Site, "SITE-Q130958"))
    assert {"CLM-SPHINX-001", "CLM-ORTH-SPHINX"} <= set(sphinx["claim_ids"])
    assert sphinx["alternative_dates"] and sphinx["alternative_dates"][0]["label"]


def test_merging_finds_the_same_place_and_keeps_different_ones_apart(s):
    before = sites.facets(s)["total"]
    r = sites.merge(s, [wd("Q39671", "Stonehenge", 51.1789, -1.8262, ("stone_circle",))], "test", origin="wikidata")
    assert r["added"] == 0 and r["updated"] == 1  # matched the researched record by its Wikidata id
    st = s.get(sites.Site, "SITE-Q39671")
    assert st.curated and {x["origin"] for x in st.sources} == {"curated", "wikidata"}
    r = sites.merge(s, [osm("n1", "Stonehenge", 51.1790, -1.8263, ("stone_circle",), wikidata="Q39671")], "test", origin="osm")
    assert r["added"] == 0 and "n1" in s.get(sites.Site, "SITE-Q39671").external_ids["osm"]
    # Two Wikidata items with generic names a few metres apart are two monuments.
    r = sites.merge(s, [wd("Q900001", "Dolmen", 45.0, 3.0), wd("Q900002", "Dolmen", 45.0001, 3.0001)], "test", origin="wikidata")
    assert r["added"] == 2
    # A named OSM record without a Wikidata tag joins a same-named site 100 m away.
    sites.merge(s, [wd("Q900003", "Pierre Levée de Saint-Test", 46.0, 1.0, ("menhir",))], "test", origin="wikidata")
    r = sites.merge(s, [osm("n77", "Pierre levée de Saint-Test", 46.0009, 1.0, ("menhir",))], "test", origin="osm")
    assert r["added"] == 0
    # Unnamed stones: only the same kind, a few metres apart.
    sites.merge(s, [osm("n10", "", 47.0, 2.0)], "test", origin="osm")
    assert sites.merge(s, [{**osm("n11", "", 47.00003, 2.0), "external_ids": {}, "keys": ["file:abc"],
                            "source": {"origin": "file", "record": "abc"}}], "test", origin="file")["added"] == 0
    assert sites.merge(s, [osm("n12", "", 47.001, 2.0)], "test", origin="osm")["added"] == 1
    assert sites.facets(s)["total"] == before + 5


def test_refreshing_twice_adds_nothing_and_new_places_are_flagged(s):
    recs = [wd("Q910001", "Test circle one", 50.0, 5.0, ("stone_circle",)), wd("Q910002", "Test circle two", 50.5, 5.5, ("stone_circle",))]
    first = sites.merge(s, recs, "refresh:wikidata", origin="wikidata")
    again = sites.merge(s, recs, "refresh:wikidata", origin="wikidata")
    assert first["added"] == 2 and again["added"] == 0
    third = sites.merge(s, recs + [wd("Q910003", "Newly found ring", 51.0, 6.0, ("stone_circle",))], "refresh:wikidata", origin="wikidata")
    assert third["new_site_ids"] == ["SITE-Q910003"]
    from datetime import datetime, timedelta, timezone

    new = sites.search(s, new_since=datetime.now(timezone.utc) - timedelta(minutes=5), q="newly found")
    assert [x["site_id"] for x in new["sites"]] == ["SITE-Q910003"]
    assert not sites.due_for_refresh(s, "wikidata", 7) and sites.due_for_refresh(s, "osm", 7)
    assert not sites.due_for_refresh(s, "osm", 0)


def test_bad_records_are_skipped_not_fatal(s):
    r = sites.merge(s, [{"name": "Nowhere", "lat": 200, "lon": 0, "source": {"origin": "file"}},
                        {"name": "", "lat": 10, "lon": 10, "source": {"origin": "file"}},
                        {"name": "Fine", "lat": 10, "lon": 10, "keys": ["file:x"], "source": {"origin": "file", "record": "x"}}],
                    "file:test.csv", origin="file")
    assert r["added"] == 1 and "2 records skipped" in r["error"]


def test_files_in_csv_geojson_kml_and_json(s):
    csv_text = "Name;Latitude;Longitude;Type;Notes\nCercle de Test;44.1;2.2;stone circle;found by LiDAR\nMenhir X;44.2;2.3;menhir;\n"
    recs = src.parse_file("survey.csv", csv_text)
    assert [r["kinds"] for r in recs] == [["stone_circle"], ["menhir"]] and recs[0]["notes"] == "found by LiDAR"
    gj = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [10.5, 40.5]}, "properties": {"name": "GJ dolmen", "type": "dolmen"}},
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [0, 2], [2, 2], [2, 0], [0, 0]]]},
         "properties": {"title": "Enclosure"}}]}
    g = src.parse_file("finds.geojson", json.dumps(gj))
    assert g[0]["lat"] == 40.5 and g[0]["kinds"] == ["dolmen"] and 0.5 < g[1]["lat"] < 1.5
    kml = ('<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>KML stone</name>'
           '<Point><coordinates>-3.5,47.5,0</coordinates></Point></Placemark></Document></kml>')
    k = src.parse_file("export.kml", kml)
    assert k[0]["name"] == "KML stone" and k[0]["lat"] == 47.5 and k[0]["lon"] == -3.5
    j = src.parse_file("list.json", json.dumps([{"name": "J site", "lat": 1.5, "lon": 2.5, "wikidata": "Q920001"}]))
    assert "wd:Q920001" in j[0]["keys"]
    first = sites.merge(s, recs + g + k + j, "file:all", origin="file")
    assert first["added"] == 6
    assert sites.merge(s, recs, "file:all", origin="file")["added"] == 0  # the same file again changes nothing


def test_wikidata_and_osm_results_become_records():
    base = [{"item": "http://www.wikidata.org/entity/Q1", "coord": "POINT(-1.5 50.25)", "label": "Test Dolmen"},
            {"item": "http://www.wikidata.org/entity/Q2", "coord": "POINT(10 45)"}]
    cls = [{"item": "http://www.wikidata.org/entity/Q1", "cl": "dolmen"}, {"item": "http://www.wikidata.org/entity/Q2", "cl": "Gorsedd stones"}]
    out = src.assemble_wikidata(base, cls, [{"item": ".../Q1", "country": "France"}], [], [], [{"item": ".../Q1", "node": "55"}], [], [])
    assert len(out) == 1 and out[0]["kinds"] == ["dolmen"] and out[0]["lat"] == 50.25 and "osm:n55" in out[0]["keys"]
    el = {"type": "way", "id": 9, "center": {"lat": 48.1, "lon": -3.2},
          "tags": {"name": "Menhir de Test", "megalith_type": "menhir", "wikidata": "Q3", "alt_name": "Peulvan;Grande Pierre"}}
    r = src.osm_element_record(el)
    assert r["kinds"] == ["menhir"] and set(r["keys"]) == {"osm:w9", "wd:Q3"} and r["alt_names"] == ["Peulvan", "Grande Pierre"]


def test_wikidata_fetch_uses_the_endpoint_and_falls_back(monkeypatch):
    calls = []

    def handler(req):
        calls.append(str(req.url))
        if "qlever" in str(req.url):
            return httpx.Response(503)
        q = req.content.decode()
        if "?coord ?label" in q.replace("%3F", "?").replace("+", " "):
            return httpx.Response(200, json={"results": {"bindings": [
                {"item": {"value": "http://www.wikidata.org/entity/Q5"}, "coord": {"value": "Point(2 48)"}, "label": {"value": "Fetched"}}]}})
        return httpx.Response(200, json={"results": {"bindings": []}})

    monkeypatch.setattr(src.time, "sleep", lambda *_: None)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = src.wikidata_records("megalithic", client=client, pause=0)
    assert out and out[0]["name"] == "Fetched" and any("query.wikidata.org" in c for c in calls)
    with pytest.raises(src.FetchError):
        src.wikidata_records("everything", client=client)


def test_orientation_check_finds_the_solstices(s):
    ng = s.get(sites.Site, "SITE-Q339503")  # Newgrange, roof-box ~134-137 degrees, horizon ~0.9 degrees
    r = sites.orientation_check(ng, tolerance=1.0)
    first = r["axes"][0]["dates"][0]
    assert first["label"] == "Mainstream date"
    assert any(h["body"] == "Sun" and h["event"].startswith("December solstice rising") for h in first["sun_moon"])
    assert 0 < r["chance_sun_moon"] < 0.5
    st = s.get(sites.Site, "SITE-Q39671")
    near = sites.orientation_check(st)["axes"][0]["dates"][0]["nearest"]
    assert near["event"] == "June solstice rising" and abs(near["off_by"]) < 2.5
    with pytest.raises(sites.SiteError):
        sites.orientation_check(sites.Site(site_id="X", lat=None, orientations=[]))


def test_sun_and_moon_directions_are_right():
    ev = {e["event"]: e["azimuth"] for e in sites.sun_moon_events(0.0, 2000)}
    assert abs(ev["equinox rising"] - 90) < 0.6 and abs(ev["June solstice rising"] - 66.6) < 0.6
    north = {e["event"]: e["azimuth"] for e in sites.sun_moon_events(51.18, -2500)}
    assert north["northern major standstill rising"] < north["June solstice rising"] < north["northern minor standstill rising"]


def test_site_api(client):
    r = client.get("/api/sites", params={"q": "stonehenge"}).json()
    assert r["total"] >= 1 and r["sites"][0]["name"] == "Stonehenge"
    pts = client.get("/api/sites/points").json()
    assert len(pts["id"]) == len(pts["lat"]) >= 130
    f = client.get("/api/sites/facets").json()
    assert f["curated"] >= 130 and f["imports"] and f["refresh"]["every_days"] == 0
    d = client.get("/api/sites/SITE-Q39671").json()
    assert d["orientation_list"] and any(l["label"] == "Wikidata" for l in d["links"])
    assert client.get("/api/sites/SITE-NOPE").status_code == 404
    o = client.get("/api/sites/SITE-Q39671/orientation", params={"tolerance": 2}).json()
    assert o["axes"] and o["dates"][-1]["label"] == "Today"
    assert client.get("/api/sites/SITE-Q39671/orientation", params={"tolerance": 50}).status_code == 422
    assert client.get("/api/sites", params={"kind": "spaceship"}).status_code == 422
    csv_text = client.get("/api/sites/export.csv", params={"curated": True}).text
    assert csv_text.startswith("site_id,category,name,lat,lon") and "Stonehenge" in csv_text
    gj = client.get("/api/sites/export.geojson", params={"q": "newgrange"}).json()
    assert gj["features"][0]["properties"]["name"] == "Newgrange"


def test_people_and_skills_add_sites_and_details(client):
    body = {"name": "Hilltop ring of eleven stones", "lat": 43.21, "lon": -2.11, "kinds": ["stone_circle"],
            "notes": "Reported in a 2026 survey.", "source": {"title": "Survey report", "url": "https://example.org/report"},
            "orientations": [{"feature": "entrance", "azimuth_deg": 121.5, "claimed_target": "midwinter sunrise"}]}
    r = client.post("/api/sites", json=body)
    assert r.status_code == 201
    site = r.json()
    assert site["status"] == "reported" and not site["matched_existing"] and site["orientations"] == 1
    again = client.post("/api/sites", json={**body, "lat": 43.2101, "origin": "skill", "added_by": "archaeoastronomy-verifier"}).json()
    assert again["matched_existing"] and again["site_id"] == site["site_id"]
    add = client.post(f"/api/sites/{site['site_id']}/additions", json={
        "alternative_dates": [{"from": "9600 BC", "proposed_by": "A. Researcher", "basis": "weathering"}],
        "orientations": [{"feature": "axis", "azimuth_deg": 301.5}], "origin": "skill", "added_by": "archaeoastronomy-verifier"}).json()
    assert add["orientations"] == 2 and add["alternatives"] == 1
    assert add["alternative_dates"][0]["label"] == "9600 BC"
    bad = client.post("/api/sites", json={**body, "source": {"url": "javascript:alert(1)"}})
    assert bad.status_code == 422
    assert client.post("/api/sites", json={**body, "lat": 95}).status_code == 422
    assert client.post(f"/api/sites/{site['site_id']}/additions", json={"alternative_dates": [{"from": "long ago"}]}).status_code == 422


def test_file_import_and_import_runs_through_the_api(client):
    r = client.post("/api/sites/import/file", json={"filename": "finds.csv", "content": "name,lat,lon,type\nNew dolmen,41.1,1.1,dolmen\n"})
    assert r.status_code == 200 and r.json()["added"] == 1
    assert client.post("/api/sites/import/file", json={"filename": "x.csv", "content": "a,b\n"}).status_code == 422
    runs = client.get("/api/sites/imports").json()["imports"]
    assert runs[0]["source"] == "file:finds.csv" and runs[0]["added"] == 1
    assert client.post("/api/sites/import", json={"source": "osm", "scope": "archaeological"}).status_code == 422
    assert client.post("/api/sites/import", json={"source": "osm", "bbox": [10, 5, 0, 6]}).status_code == 422


def test_leads_come_from_openalex():
    def handler(req):
        assert req.url.host == "api.openalex.org"
        return httpx.Response(200, json={"results": [{"id": "W1", "display_name": "A new stone circle in &amp; around X",
                                                       "publication_date": "2026-09-01", "doi": "https://doi.org/10.1/x",
                                                       "primary_location": {"source": {"display_name": "Antiquity"}}}]})
    out = src.leads(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert out == [out[0]] and out[0]["title"] == "A new stone circle in & around X" and out[0]["doi"] == "10.1/x"


def test_shipped_seed_files_are_well_formed():
    from app.sites import SEED_DIR

    cur = json.loads((SEED_DIR / "curated.json").read_text(encoding="utf-8"))
    assert cur["count"] == len(cur["records"]) >= 130
    for r in cur["records"]:
        sites.normalise(r, "curated")  # every researched record passes the same checks as any import
    wdp = SEED_DIR / "wikidata_megalithic.json"
    if wdp.exists():
        w = json.loads(wdp.read_text(encoding="utf-8"))
        assert w["license"] == "CC0-1.0" and w["count"] > 15000
        for r in w["records"][:500]:
            sites.normalise(r, "wikidata")
    obp = SEED_DIR / "wikidata_objects.json"
    if obp.exists():
        o = json.loads(obp.read_text(encoding="utf-8"))
        assert o["scope"] == "objects" and o["count"] == len(o["records"]) > 1000
        for r in o["records"]:
            assert sites.normalise(r, "wikidata")["category"] in ("object", "site")


# ---------------------------------------------------------------- objects: artefacts, tools, devices and texts

def test_researched_objects_load_with_where_found_where_held_and_both_readings(s):
    f = sites.facets(s)
    assert f["categories"]["object"] >= 60 and f["objects_curated"] >= 60
    ak = sites.detail(s.get(sites.Site, "OBJ-Q182324"))  # Antikythera mechanism
    assert ak["category"] == "object" and ak["held_at"] and ak["found_at"]["place"] and ak["material"]
    assert ak["mainstream_reading"]["summary"] and ak["mainstream_date"]["label"].endswith("BC")
    contested = [x for x in s.query(sites.Site).filter(sites.Site.category == "object") if x.alternative_readings]
    assert len(contested) >= 20
    only = sites.search(s, category="object", limit=200)
    assert only["total"] == f["categories"]["object"] and all(x["category"] == "object" for x in only["sites"])
    assert all(x["category"] == "site" for x in sites.search(s, category="site", limit=50)["sites"])


def test_objects_and_sites_never_merge(s):
    st = s.get(sites.Site, "SITE-Q39671")  # Stonehenge
    out, merged = sites.add_site(s, {"name": "Stonehenge", "category": "object", "kinds": ["tool"], "lat": st.lat, "lon": st.lon})
    assert not merged and out["site_id"].startswith("OBJ-") and s.get(sites.Site, "SITE-Q39671").category == "site"
    loose, _ = sites.add_site(s, {"name": "Unprovenanced bronze disc", "category": "object", "kinds": ["astronomical_instrument"]})
    assert loose["lat"] is None and loose["category"] == "object"  # objects can be on file without a find spot
    with pytest.raises(sites.SiteError):
        sites.add_site(s, {"name": "A place with no position", "kinds": ["dolmen"]})


def test_dates_in_years_ago_and_deep_time():
    assert sites.year_value("3200 BC") == -3199 and sites.year_value("AD 600") == 600
    assert sites.year_value("c. 2,000 years BP") == -50 and sites.year_value("12,000 BP") == -10050
    assert sites.date_label(sites.year_value("66 million years ago")) == "66 million years ago"
    assert sites.date_label(sites.year_value("c. 3 billion years BP")) == "3 billion years ago"
    assert sites.year_value("33 BC ± 400 years") == -32


def test_wikidata_artefacts_become_object_records():
    base = [{"item": "Q1", "label": "Gold hoard of Somewhere", "cl": "hoard"},
            {"item": "Q2", "label": "Penny Black", "cl": "postage stamp"},
            {"item": "Q3", "label": "Strange iron cube", "cl": "out-of-place artifact"},
            {"item": "Q4", "label": "Carved rock of Elsewhere", "cl": "petroglyph"},
            {"item": "Q5", "label": "Bronze sword of Nowhere", "cl": "archaeological artefact"},
            {"item": "Q6", "label": "A modern replica", "cl": "archaeological artefact"}]
    recs = src.assemble_wikidata_objects(
        base, coord=[{"item": "Q4", "c": "Point(10.5 59.1)"}],
        found=[{"item": "Q1", "pl": "Somewhere", "pc": "Point(-1.5 52.0)"}],
        coll=[{"item": "Q1", "cl": "British Museum"}], mat=[{"item": "Q1", "ml": "gold"}],
        date=[{"item": "Q1", "inc": "-0799-01-01T00:00:00Z", "disc": "1992-11-16T00:00:00Z"}, {"item": "Q6", "inc": "1995-01-01T00:00:00Z"}],
        desc=[{"item": "Q1", "desc": "hoard of gold torcs"}])
    by = {r["keys"][0]: r for r in recs}
    assert set(by) == {"wd:Q1", "wd:Q3", "wd:Q4", "wd:Q5"}  # no stamps, nothing made in modern times
    h = by["wd:Q1"]
    assert h["kinds"] == ["hoard"] and h["held_at"] == "British Museum" and h["material"] == "gold"
    assert (h["lat"], h["lon"]) == (52.0, -1.5) and h["found_at"]["year_found"] == 1992  # mapped where it was found
    assert h["mainstream_date"]["from"] == "800 BC" and h["mainstream_reading"]["summary"] == "Hoard of gold torcs."
    assert by["wd:Q3"]["status"] == "contested_interpretation" and by["wd:Q3"]["lat"] is None
    assert by["wd:Q4"]["category"] == "site" and by["wd:Q4"]["kinds"] == ["rock_art"]
    assert by["wd:Q5"]["kinds"] == ["weapon"]
    for r in recs:
        sites.normalise(r, "wikidata")


def test_object_refresh_merges_into_researched_objects(s, monkeypatch):
    rec = {"name": "Antikythera mechanism", "category": "object", "kinds": ["mechanism"], "lat": 35.86, "lon": 23.3,
           "held_at": "Somewhere else", "keys": ["wd:Q182324"], "source": {"origin": "wikidata", "record": "Q182324"},
           "mainstream_date": {"from": "AD 1", "basis": "Wikidata"}}
    new = {"name": "Newly listed bronze mirror", "category": "object", "kinds": ["metalwork"], "keys": ["wd:Q999999999"],
           "source": {"origin": "wikidata", "record": "Q999999999"}}
    monkeypatch.setattr(src, "wikidata_object_records", lambda: [rec, new])
    factory = lambda: s  # noqa: E731
    s.close = lambda: None
    run = sites.refresh(factory, "wikidata_objects")
    assert run["added"] == 1 and run["updated"] == 1 and run["scope"] == "objects"
    ak = s.get(sites.Site, "OBJ-Q182324")
    assert ak.curated and ak.held_at != "Somewhere else" and ak.mainstream_date["from"].endswith("BC")  # research wins
    assert s.get(sites.Site, "OBJ-Q999999999").category == "object"


def test_object_api(client):
    r = client.get("/api/sites", params={"category": "object", "q": "antikythera"})
    assert r.status_code == 200 and r.json()["sites"][0]["site_id"] == "OBJ-Q182324"
    assert client.get("/api/sites", params={"category": "nonsense"}).status_code == 422
    made = client.post("/api/sites", json={"name": "Bronze disc from a dealer", "category": "object", "kinds": ["astronomical_instrument"],
                                           "material": "bronze", "held_at": "Private collection",
                                           "alternative_readings": [{"summary": "A star map of the Pleiades.", "proposed_by": "A reader"}]})
    assert made.status_code == 201, made.text
    oid = made.json()["site_id"]
    assert oid.startswith("OBJ-") and made.json()["lat"] is None
    add = client.post(f"/api/sites/{oid}/additions", json={"status": "contested_authenticity",
                                                            "found_at": {"place": "Said to be from a field near Nebra", "year_found": 1999},
                                                            "mainstream_reading": {"summary": "A modern copy."}})
    assert add.status_code == 200, add.text
    d = add.json()
    assert d["status"] == "contested_authenticity" and d["found_at"]["year_found"] == 1999 and d["mainstream_reading"]["summary"]
    assert client.post("/api/sites", json={"name": "A site with no position"}).status_code in (400, 422)
    pts = client.get("/api/sites/points", params={"category": "object"}).json()
    assert pts and client.get("/api/sites/export.csv", params={"category": "object"}).text.startswith("site_id,category")
