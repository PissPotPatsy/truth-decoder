"""Sky engine: checked against values astronomers publish."""
import numpy as np
import pytest

from app import sky


def test_polaris_declination_in_2000():
    _, dec = sky.star_radec("Polaris", 2000.0)
    assert dec == pytest.approx(89.264, abs=0.005)


def test_thuban_was_nearest_the_pole_around_2800_bc():
    years = np.arange(-3300.0, -2300.0, 10.0)
    _, dec = sky.star_radec("Thuban", years)
    best = years[int(np.argmax(dec))]
    assert -2950 <= best <= -2700  # commonly given as about 2830 BC
    assert dec.max() > 89.8


def test_equinox_moves_through_the_zodiac_on_the_iau_boundaries():
    eq = lambda y: sky.compute(30.0, y, stars=["Sirius"])["equinox_constellation"]  # noqa: E731
    assert eq(2000) == "Pisces"
    assert eq(-500) == "Aries"
    assert eq(2700) == "Aquarius"  # enters Aquarius in AD 2597 on the IAU boundaries
    assert eq(-10499) == "Leo"


def test_obliquity_now_and_long_ago():
    assert sky.obliquity(2000.0) == pytest.approx(23.4393, abs=0.001)
    assert 24.0 < sky.obliquity(-8000.0) < 24.3


def test_equinox_sun_rises_due_east_at_any_epoch():
    # Why the Sphinx's eastward gaze can't date it: the equinox sun rises in the east in every era.
    for y in (-10499, -2559, 2000):
        az = sky.compute(29.975, y, stars=["Sirius"])["sun"]["march_equinox"]["rising_azimuth"]
        assert az == pytest.approx(90.0, abs=0.7)


def test_meridian_altitude_sides_and_culminations():
    up = sky.meridian_altitude(88.66, 29.98, "north", "upper", refraction=False)
    low = sky.meridian_altitude(88.66, 29.98, "north", "lower", refraction=False)
    assert up["alt"] == pytest.approx(31.32, abs=0.01) and low["alt"] == pytest.approx(28.64, abs=0.01)
    assert sky.meridian_altitude(-21.0, 29.98, "south", refraction=False)["alt"] == pytest.approx(39.02, abs=0.01)
    assert sky.meridian_altitude(-21.0, 29.98, "north", "upper") is None


def test_refraction_formulas():
    assert sky.bennett_refraction(0.0) == pytest.approx(0.575, abs=0.01)
    assert sky.saemundsson_refraction(45.0) == pytest.approx(1.0 / 60, abs=0.002)


def test_when_solver_finds_the_shaft_dates():
    w = sky.when("Alnitak", 29.9792, "meridian_altitude", 45.0, "south", -4000, 0, 25)
    assert len(w["crossings"]) == 1 and -2600 < w["crossings"][0]["year"] < -2400


def test_alignment_check_reports_fit_and_baseline():
    spec = {"site": {"lat": 29.9792}, "tolerance": 1.0, "years": [-2559, -10499], "targets": [
        {"star": "Alnitak", "value": 45.0, "side": "south"}, {"star": "Sirius", "value": 39.5, "side": "south"}]}
    r = sky.alignment_check(spec)
    first = r["rows"][0]
    assert abs(first["at_years"][0]["off_by"]) < 1.0 and abs(first["at_years"][1]["off_by"]) > 20
    assert 0 < r["joint_baseline"]["share_of_centuries"] < 0.5


def test_bad_inputs_are_refused():
    with pytest.raises(sky.SkyError):
        sky.get_star("Nibiru")
    with pytest.raises(sky.SkyError):
        sky.compute(30.0, -2_000_000)
    with pytest.raises(sky.SkyError):
        sky.compute(95.0, 2000)


def test_sky_api(tmp_path):
    from tests.test_api import _client

    with _client(tmp_path) as c:
        info = c.get("/api/sky").json()
        assert len(info["stars"]) == 35 and "giza" in info["sites"]
        r = c.post("/api/sky/compute", json={"lat": 29.9792, "year": -2559}).json()
        assert r["year_label"] == "2560 BC" and len(r["stars"]) == 35
        w = c.post("/api/sky/when", json={"star": "Sirius", "lat": 29.9792, "target": 39.5, "side": "south"}).json()
        assert w["crossings"]
        m = c.post("/api/sky/matches", json={"lat": 29.9792, "year": -2559, "quantity": "meridian_altitude", "value": 45, "side": "south"}).json()
        assert "Alnitak" in [x["name"] for x in m["matches"]] and m["baseline"]["stars_checked"] == 35
        assert c.post("/api/sky/when", json={"star": "Nibiru", "lat": 30, "target": 10}).status_code == 422
        assert c.post("/api/sky/compute", json={"lat": 30, "year": -2_000_000}).status_code == 422


def test_ages_of_the_equinox_on_iau_boundaries():
    ages = {a["constellation"]: a for a in sky.precession(-3000, 3000)["ages"]}
    assert -80 <= ages["Pisces"]["from"] <= -55  # about 68 BC
    assert 2590 <= ages["Aquarius"]["from"] <= 2605  # about AD 2597


# ---------------------------------------------------------------- deep time
def test_laskar_frame_agrees_with_erfa_near_the_present():
    from app import deeptime as dt
    for y, limit in ((0.0, 15), (-1000.0, 15), (-5000.0, 120)):
        ang = dt._angle(dt._vondrak([y]), dt.laskar_matrix([y]))[0] * 3600
        assert ang < limit  # arcseconds: two independent models agree closely over the last few thousand years


def test_blend_has_no_jump():
    from app import deeptime as dt
    years = np.arange(-26000.0, -14000.0, 250.0)
    f = dt.frame(years)
    steps = dt._angle(f[:-1], f[1:]) * 3600
    assert steps.max() < 1.1 * np.median(steps)  # each step is just precession, about 3.5 degrees per 250 years


def test_obliquity_stays_in_its_known_range_for_a_million_years():
    eps = sky.obliquity(np.linspace(-999_999, 0, 400))
    assert 22.0 < eps.min() and eps.max() < 24.6


def test_earth_model_spread_is_reported_honestly():
    em = sky.earth_model(-150_000)
    assert em["flattening_deg"] > 3 and em["spread_deg"] >= em["flattening_deg"]
    deep = sky.earth_model(-500_000)
    assert deep["flattening_deg"] is None and deep["flattening_if_trend_continued_deg"] > 30 and 0.3 < deep["tides_deg"] < 2


def test_stars_move_and_change_brightness_over_500000_years():
    r = sky.compute(29.9792, -499_999, stars=["Sirius", "Arcturus", "Aldebaran", "Alnitak"], catalogue="full")
    by = {s["name"]: s for s in r["stars"]}
    assert 1.3 < by["Sirius"]["vmag_then"] < 1.7 and by["Arcturus"]["vmag_then"] > 3.5 and by["Aldebaran"]["vmag_then"] < 0
    assert by["Sirius"]["uncertainty_deg"] > by["Alnitak"]["uncertainty_deg"]
    assert r["deep_time"] and r["earth_model"]["flattening_if_trend_continued_deg"] > 30


def test_error_bars_grow_with_time():
    from app import starcat
    i = starcat.find("Sirius", "full")
    near = starcat.uncertainty("full", -10_000, [i])["radius_deg"][0]
    far = starcat.uncertainty("full", -500_000, [i])["radius_deg"][0]
    assert far > 5 * near
    # A star's error bar doesn't depend on which other stars are in the request.
    assert starcat.uncertainty("full", -500_000, [3, i, 8])["radius_deg"][1] == pytest.approx(far)


def test_full_catalogue_and_names():
    from app import starcat
    assert len(starcat.full()) > 2000
    for n in ("Kochab", "Alcyone (Pleiades)", "Zeta Orionis", "HIP 26727", "Toliman"):
        starcat.find(n, "full")
    names = [s["name"] for s in starcat.full()]
    assert len(names) == len(set(names))
    r = sky.compute(30.0, -300_000)
    assert r["catalogue"] == "full" and 100 < len(r["stars"]) <= 250
    mags = [s["vmag_then"] for s in r["stars"]]
    assert mags == sorted(mags) and max(mags) <= 5.0


def test_deep_when_and_alignment():
    w = sky.when("Alnitak", 29.9792, "meridian_altitude", 45.0, "south", -60_000, -20_000)
    assert w["crossings"] and all("earth_model" in c and "star_uncertainty_deg" in c for c in w["crossings"])
    spec = {"site": {"lat": 29.9792}, "years": [-2559, -99_999], "targets": [{"star": "Alnitak", "value": 45.0, "side": "south"}]}
    r = sky.alignment_check(spec)
    deep = r["rows"][0]["at_years"][1]
    assert deep["year_label"] == "100,000 BC" and "earth_model" in deep and r["joint_baseline"]["catalogue"] == "full"


def test_deep_sky_api(tmp_path):
    from tests.test_api import _client

    with _client(tmp_path) as c:
        info = c.get("/api/sky").json()
        assert info["min_year"] == -999_999 and info["catalogues"]["full"]["stars"] > 2000
        r = c.post("/api/sky/compute", json={"lat": 29.9792, "year": -499_999, "limit": 50}).json()
        assert r["year_label"] == "500,000 BC" and len(r["stars"]) == 50 and "uncertainty_deg" in r["stars"][0]
        m = c.post("/api/sky/matches", json={"lat": 29.9792, "year": -499_999, "quantity": "meridian_altitude", "value": 45, "side": "south"}).json()
        assert m["baseline"]["catalogue"] == "full" and m["baseline"]["brighter_than"] == 4.0
        p = c.get("/api/sky/precession?from_year=-512999&to_year=-487000&at=-499999").json()
        assert p["stars_at_label"] == "500,000 BC" and p["stars"]
        assert c.get("/api/sky/precession?from_year=-900000&to_year=0").status_code == 422
