"""Astronomy fixes from the December 2026 audit (findings S1 to S11)."""
import json

import numpy as np
import pytest

from app import deeptime, sites, sky, starcat


def _site(lat, azimuths, year=-2559, horizon=None):
    return sites.Site(site_id="X", name="Test site", lat=lat, lon=0.0, mainstream_date={"from": sky.year_label(year)},
                      orientations=[{"feature": "axis", "azimuth_deg": a, "horizon_altitude_deg": horizon} for a in azimuths])


def _years(w):
    return [c["year"] for c in w["crossings"]]


# ---------------------------------------------------------------- S1 and S8: when did it fit?
@pytest.mark.parametrize("star, lat, target", [("Vega", 51.1789, 30), ("Deneb", 53.6947, 60)])
def test_when_reports_no_date_where_a_star_only_changes_sides(star, lat, target):
    # The upper crossing moves from north to south of overhead, so the value drops from 90 without passing the target.
    w = sky.when(star, lat, "meridian_altitude", target, "north")
    for y in _years(w):
        assert float(sky.quantity_series(star, lat, "meridian_altitude", [y], "north")[0]) == pytest.approx(target, abs=0.05)
    if star == "Vega":
        assert w["crossings"] == []


def test_when_finds_the_same_dates_whichever_crossing_they_are_on():
    # Looking north from 50° N: 'any' must hold every date the upper and lower crossings give, where each one applies.
    for star, lat, target in (("Vega", 51.18, 88.0), ("Capella", 55.0, 12.0), ("Deneb", 53.69, 20.0), ("Alkaid", 50.0, 75.0)):
        together = _years(sky.when(star, lat, "meridian_altitude", target, "north"))
        upper = _years(sky.when(star, lat, "meridian_altitude", target, "north", culmination="upper"))
        assert set(upper) <= set(together)
        for y in together:
            assert float(sky.quantity_series(star, lat, "meridian_altitude", [y], "north")[0]) == pytest.approx(target, abs=0.05)


def test_the_giza_shaft_dates_still_hold():
    assert _years(sky.when("Thuban", 29.9792, "meridian_altitude", 32.6, "north", -4000, 0, 25)) == [-3254, -2336]


def test_when_finds_dates_next_to_the_limit_of_rising():
    w = sky.when("Thuban", 21.2, "rising_azimuth", 2.638)
    assert any(abs(y - -6789) <= 3 for y in _years(w)) and any(abs(y - 1244) <= 3 for y in _years(w))


def test_when_finds_both_dates_either_side_of_a_turning_point():
    years = np.arange(-3300.0, -2300.0, 1.0)
    _, dec = sky.star_radec("Thuban", years)
    k = int(np.argmax(dec))
    target = float(dec[k]) - 0.0001  # reached twice, a few years apart, between two sampled dates
    found = _years(sky.when("Thuban", 30.0, "declination", target, "auto", -4000, 0, 50))
    assert len(found) == 2 and found[0] <= years[k] <= found[1]


def test_when_can_search_up_to_the_last_year_whatever_the_step():
    assert sky.when("Polaris", 30.0, "declination", 89.0, "auto", -12_990, sky.MAX_YEAR)["crossings"]


# ---------------------------------------------------------------- S2 and S9: high latitudes and high horizons
@pytest.mark.parametrize("lat", [70, -70, 88])
def test_the_sky_report_works_in_polar_night(lat):
    sun = sky.compute(lat, 2000, stars=["Sirius"])["sun"]
    assert sun["december_solstice" if lat > 0 else "june_solstice"]["noon_altitude"] is None
    assert sun["june_solstice" if lat > 0 else "december_solstice"]["noon_altitude"] > 20


def test_a_star_that_never_clears_the_hills_is_not_called_never_setting():
    polaris = lambda lat, hz: sky.compute(lat, 2000, hz, stars=["Polaris"])["stars"][0]["never_sets"]  # noqa: E731
    assert not polaris(10, 20) and not polaris(5, 10) and not polaris(25, 30)
    assert polaris(10, 0) and polaris(50, 20)
    assert sky.compute(-50, 2000, stars=["Achernar"])["stars"][0]["never_sets"]
    assert not sky.compute(-50, 2000, stars=["Polaris"])["stars"][0]["never_sets"]


# ---------------------------------------------------------------- S3 and S11: one star list in deep time
@pytest.mark.parametrize("star", ["Castor", "Vega", "Procyon", "Achernar"])
def test_deep_time_answers_agree_with_each_other(star):
    y = -499_999
    whole = sky.compute(30.0, y, stars=[star])["stars"][0]["upper_culmination"]
    r = sky.alignment_check({"site": {"lat": 30.0}, "years": [y], "from_year": y - 1000, "to_year": y + 1000,
                             "targets": [{"star": star, "value": 60.0, "side": "auto"}]})
    assert r["rows"][0]["at_years"][0]["value"] == whole["alt"]
    assert sky.when(star, 30.0, "declination", 0.0, "auto", -100_000, 0)["catalogue"] == "full"
    assert sky.star_radec(star, y) == sky.star_radec(star, y, "full")
    assert sky.when(star, 30.0, "declination", 0.0)["catalogue"] == "classic"  # recent dates keep the 35-star values


@pytest.mark.parametrize("star, least", [("Castor", 11.0), ("Vega", 5.0), ("Achernar", 7.0), ("Thuban", 5.0)])
def test_error_bars_cover_velocities_the_catalogues_disagree_about(star, least):
    for cat in starcat.CATALOGUES:
        assert starcat.arrays(cat)["e_rv"][starcat.find(star, cat)] >= least


def test_error_bars_stay_as_measured_where_the_catalogues_agree():
    assert starcat.arrays("full")["e_rv"][starcat.find("Sirius", "full")] == 0.4


def test_a_star_is_not_listed_as_its_own_rival():
    # The two star lists name it differently: "Alcyone (Pleiades)" and "Alcyone".
    for y in (0, -29_999, -99_999):
        v = float(sky.quantity_series("Alcyone (Pleiades)", 29.9792, "meridian_altitude", [y], "auto")[0])
        r = sky.alignment_check({"site": {"lat": 29.9792}, "years": [y, -59_999], "from_year": -101_000, "to_year": 2000,
                                 "targets": [{"star": "Alcyone (Pleiades)", "value": v, "side": "auto"}]})
        assert not [n for n in r["rows"][0]["at_years"][0]["other_stars_within_tolerance"] if n.startswith("Alcyone")]


# ---------------------------------------------------------------- the four shafts, by both star lists
def test_the_joint_chance_figure_is_given_for_both_star_lists():
    shafts = [("Alnitak", 45.0, "south"), ("Sirius", 39.5, "south"), ("Thuban", 32.5, "north"), ("Kochab", 39.0, "north")]
    r = sky.alignment_check({"site": {"lat": 29.9792}, "years": [-2559], "targets": [{"star": s, "value": v, "side": d} for s, v, d in shafts]})
    few, many = r["joint_baseline"], r["joint_baseline_full"]
    assert few["catalogue"] == "classic" and few["stars_checked"] == 35
    assert many["catalogue"] == "full" and many["brighter_than"] == 4.0 and many["stars_checked"] > 400
    assert many["share_of_centuries"] > few["share_of_centuries"]
    assert r["rows"][0]["at_years"][0]["stars_considered"] == 35
    assert (few["share_of_centuries"], many["share_of_centuries"]) == (0.027, 0.073)
    deep = sky.alignment_check({"site": {"lat": 29.9792}, "years": [-99_999], "targets": [{"star": "Alnitak", "value": 45.0}]})
    assert deep["joint_baseline"]["catalogue"] == "full" and deep["joint_baseline_full"] is None


# ---------------------------------------------------------------- S4, S5 and S6: site pages
def test_the_pole_star_is_picked_from_every_star_to_magnitude_4():
    assert sites.pole_star(30.0, -10_499)["name"] == "Theta Herculis"
    assert sites.pole_star(30.0, -10_499)["from_pole_deg"] == pytest.approx(4.49, abs=0.05)
    assert sites.pole_star(30.0, -8749)["name"] == "Eta Herculis"
    assert sites.pole_star(30.0, -4999)["name"] == "Edasich"  # "Ed Asich" in XHIP
    assert starcat.find("Ed Asich", "full") == starcat.find("Edasich", "full")
    for year, name in ((-2559, "Thuban"), (0, "Kochab"), (2000, "Polaris")):
        assert sites.pole_star(30.0, year)["name"] == name
    assert sites.pole_star(30.0, 2000)["stars_considered"] > 400


def test_an_axis_is_checked_against_every_star_to_magnitude_2():
    newgrange = sites.orientation_check(_site(53.6947, [317.48], -3149, horizon=0.92))
    first = newgrange["axes"][0]["dates"][0]
    assert "Menkalinan" in [s["name"] for s in first["stars"]]
    assert newgrange["axes"][0]["dates"][-1]["stars_considered"] == 49  # today
    assert 0 < newgrange["chance_stars"] < 1


def test_a_north_axis_works_inside_the_arctic_circle():
    r = sites.orientation_check(_site(70.0, [2.0]))
    assert r["axes"][0]["dates"][0]["pole_star"]["name"] == "Thuban"


def test_the_chance_of_a_sun_or_moon_match_uses_each_axis_own_horizon():
    r = sites.orientation_check(_site(-13.1633, [61.0], 1450, horizon=14.6))
    axis, other = r["axes"]
    assert (axis["horizon_deg"], other["horizon_deg"]) == (14.6, 0.0)
    solstice = [e for e in other["dates"][0]["sun_moon"] + [other["dates"][0]["nearest"]] if e["event"] == "December solstice setting"]
    assert not solstice or solstice[0]["azimuth"] == pytest.approx(245.60, abs=0.02)
    fine = np.arange(0, 360, 0.01)
    hit = np.zeros(len(fine), bool)
    for grid, hz in ((fine, 14.6), ((fine + 180) % 360, 0.0)):
        for e in sites.sun_moon_events(-13.1633, 1450, hz):
            hit |= np.abs((grid - e["azimuth"] + 180) % 360 - 180) <= 1.0
    assert axis["chance_sun_moon"] == other["chance_sun_moon"] == pytest.approx(hit.mean(), abs=0.003)
    assert axis["chance_sun_moon"] > r["chance_sun_moon"] == pytest.approx(0.089, abs=0.003)
    assert any("other end" in n for n in r["notes"])


# ---------------------------------------------------------------- S7: placeholders in the star list
def test_no_star_carries_a_placeholder_error():
    raw = json.loads((starcat.SEED / "deep" / "stars_deep.json").read_text(encoding="utf-8"))
    k = raw["fields"].index("e_rv_km_s")
    assert len(raw["stars"]) == 2742 and not [r[0] for r in raw["stars"] if (r[k] or 0) >= 999]
    i = starcat.find("Alpha Arae", "full")
    assert starcat.uncertainty("full", -499_999, [i])["radius_deg"][0] < 5
    assert starcat.flags("full", i) == ["no_radial_velocity"]


def test_the_build_script_reads_999_as_no_measured_velocity():
    from scripts.build_deep_catalogue import build
    row = {"HIP": "85792", "RAJ2000": "262.96", "DEJ2000": "-49.87", "Plx": "12.2", "e_Plx": "0.85", "pmRA": "-33.17", "e_pmRA": "0.54",
           "pmDE": "-67.22", "e_pmDE": "0.28", "RV": "0.00", "e_RV": "999.00", "vmag": "2.84", "SpType": "B2Ve", "Lc": "5", "Name": "Alpha Arae"}
    out = build([row, {**row, "HIP": "1", "RV": "5.0", "e_RV": "2.0"}])
    at = {s[0]: dict(zip(out["fields"], s)) for s in out["stars"]}
    assert at[85792]["rv_km_s"] is None and at[85792]["e_rv_km_s"] is None
    assert at[1]["rv_km_s"] == 5.0 and at[1]["e_rv_km_s"] == 2.0


# ---------------------------------------------------------------- S10 and S11: Earth's orientation and the date window
def test_the_sky_cannot_be_turned_by_more_than_half_a_circle():
    assert deeptime.earth_model_spread([-999_999.0])["flattening_if_trend_continued"][0] == 180
    em = sky.earth_model(-999_999)
    assert em["flattening_if_trend_continued_deg"] == 180 and "any direction" in em["note"]
    assert "any direction" not in sky.earth_model(-500_000)["note"]


def test_the_chance_window_holds_the_date_asked_about():
    assert sky.baseline_window(-2559) == {}
    for y in (-15_000, -19_000, -100_000, 3500):
        w = sky.baseline_window(y)
        assert w["from_year"] <= y <= w["to_year"]
    assert sky.baseline_window(-100_000) == {"from_year": -126_000, "to_year": -74_000}
    assert sky.baseline_window(-999_999)["from_year"] == sky.MIN_YEAR
    b = sky.baseline(30.0, "rising_azimuth", 90.0, **sky.baseline_window(-15_000))
    assert b["from_year"] == -15_000 and b["catalogue"] == "classic"


def test_published_shaft_shares_match_the_angles_on_file():
    """The reference and ADR-007 quote two figures; recompute them from the angles in the gold set."""
    import json
    from pathlib import Path

    from app import anomalies
    root = Path(__file__).resolve().parents[2]
    gold = json.loads((root / "backend/seed/gold_set.json").read_text(encoding="utf-8"))
    shafts = next(a for a in gold["anomalies"] if a["anomaly_id"] == "ANOM-PYRAMID-SHAFTS")
    result = anomalies.run_checks(shafts)[0]["result"]
    figures = [f"{result[k]['share_of_centuries'] * 100:.1f}%" for k in ("joint_baseline", "joint_baseline_full")]
    for doc in ("docs/REFERENCE.md", "docs/adr/ADR-007-sky-engine.md"):
        text = (root / doc).read_text(encoding="utf-8")
        assert [f for f in figures if f not in text] == [], doc
