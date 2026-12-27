"""The third review of stone and wear: the range of dates, trial losses, years and periods, and which stone a phrase names."""
import copy
import random

import pytest

from app import erosion

SPHINX = {k: v for k, v in erosion.load().presets["sphinx"].items() if k in ("rate_class", "region", "process", "exposure", "starts")}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    db = tmp_path_factory.mktemp("physical3") / "td.db"
    with TestClient(create_app(Settings.from_env(overrides={"database_url": f"sqlite:///{db}", "llm_mode": "fake", "sites_seed": "curated", "sites_refresh_days": 0}))) as c:
        yield c


# ---------------------------------------------------------------- the range of dates
def a_question(rnd):
    """A random question: any stone or own rate, with or without rain, cover periods with gaps, and any loss."""
    q = {"measured_mm": sorted(10 ** rnd.uniform(-1, 4) for _ in range(2)) if rnd.random() < 0.5 else [10 ** rnd.uniform(-1, 4)] * 2}
    if rnd.random() < 0.6:
        q["rate_class"] = rnd.choice(list(erosion.CLASSES))
    else:
        low = 10 ** rnd.uniform(-1, 3)
        q["rate"] = [low, low * rnd.choice([1, 1.2, 10])]
    if rnd.random() < 0.6:
        q["region"] = rnd.choice([c["id"] for c in erosion.load().climates])
        q["process"] = rnd.choice(["any", "rain"])
    cuts = sorted(rnd.sample(range(-20000, 2000, 50), 2 * rnd.randint(0, 3)))
    q["exposure"] = [{"from": a, "to": b, "low": (s := sorted(rnd.random() for _ in range(2)))[0], "high": s[1]} for a, b in zip(cuts[::2], cuts[1::2])]
    q["buried_share"] = rnd.choice([0, 0, 0.3])
    return q


@pytest.mark.parametrize("seed", range(40))
def test_offering_another_date_never_changes_whether_a_date_is_in(seed):
    rnd = random.Random(seed)
    q, dates = a_question(rnd), rnd.sample(range(-30000, 1900), 3)
    others = [rnd.randint(erosion.OLDEST, 2020) for _ in range(4)] + [erosion.OLDEST]
    told = lambda r: {s["year"]: (s["inside"], s["fit"], s["loss_mm"]) for s in r["starts"] if s["year"] in dates}  # noqa: E731
    alone = erosion.run({**q, "starts": [{"year": y} for y in dates]})
    crowd = erosion.run({**q, "starts": [{"year": y} for y in rnd.sample(dates + others, 8)]})
    back = erosion.run({**q, "starts": [{"year": y} for y in dates], "try_from": rnd.randint(-90000, -31000), "try_to": 1950})
    one = erosion.run({**q, "starts": [{"year": dates[0]}]})
    assert told(alone) == told(crowd) == told(back) and told(one).items() <= told(alone).items()
    same = ("from", "to", "reaches_oldest")
    assert (alone["age"] and [alone["age"][k] for k in same]) == (crowd["age"] and [crowd["age"][k] for k in same]) == (back["age"] and [back["age"][k] for k in same])


@pytest.mark.parametrize("seed", range(100, 125))
def test_a_date_is_in_when_it_fits_well_enough_and_only_then(seed):
    rnd = random.Random(seed)
    r = erosion.run({**a_question(rnd), "starts": [{"year": y} for y in rnd.sample(range(-60000, 2000), 12)]})
    for s in r["starts"]:
        assert 0 <= s["fit"] <= 1
        if r["age"]:
            assert s["inside"] == (s["fit"] >= erosion.CUT) or s["fit"] == pytest.approx(erosion.CUT, abs=0.002)
            assert s["inside"] == (r["age"]["from"] <= s["year"] <= r["age"]["to"]) or min(abs(s["year"] - r["age"][k]) for k in ("from", "to")) <= 2
        else:
            assert not s["inside"]


def test_a_very_old_date_does_not_push_the_others_out():
    ask = lambda extra: erosion.run({**SPHINX, "measured_mm": [1000, 1000], "starts": [*SPHINX["starts"], *({"year": y} for y in extra)]})  # noqa: E731
    before, after = ask([]), ask([-50000, -100000])
    ins = lambda r: {s["year"] for s in r["starts"] if s["inside"]}  # noqa: E731
    assert ins(before) == ins(after) & ins(before) and {-2500, -5000} <= ins(before)
    assert "26%" in before["range_rule"] and "90%" in before["range_rule"] and "matter" in before["range_rule"]


@pytest.mark.parametrize("rate, mm, truth", [([50, 50], 10, 1826), ([10, 20], 1, 1955), ([50, 60], 55, 1022), ([50, 50], 40, 1226), ([50, 50], 0.001, 2026), ([50, 50], 4000, -77974)])
def test_the_range_is_as_fine_as_the_answer(rate, mm, truth):
    """One steady rate and no cover, so the best date is a sum done by hand: the loss over the rate."""
    r = erosion.run({"rate": rate, "starts": [{"year": -2500}], "measured_mm": [mm, mm]})
    a = r["age"]
    assert a["best"] == pytest.approx(truth, abs=max(2, (2026 - truth) * 0.02)) and a["from"] <= truth <= a["to"]
    assert 2026 - a["from"] < 4 * max(1, 2026 - truth) and "can't reach" not in (r["age_note"] or "")


def test_cannot_reach_is_said_only_of_a_loss_too_big():
    big = erosion.run({"rate": [50, 50], "starts": [{"year": -2500}], "measured_mm": [50_000, 50_000]})
    assert big["age"] is None and "can't reach" in big["age_note"] and "wear faster" in big["age_note"] and "100,000 BC" in big["age_note"]
    assert all(not s["inside"] and s["fit"] == 0 for s in big["starts"])
    small = erosion.run({"rate": [50, 50], "starts": [{"year": -2500}], "measured_mm": [0.01, 0.01]})
    assert small["age"] and "wear faster" not in (small["age_note"] or "")
    covered = erosion.run({"rate": [50, 50], "starts": [{"year": -2500}], "measured_mm": [5, 5], "exposure": [{"from": -3000, "to": 2026, "low": 0, "high": 0}]})
    assert covered["age"] is None and "covered" in covered["age_note"] and "faster" not in covered["age_note"]


# ---------------------------------------------------------------- trial losses
def test_three_trial_losses_stand_side_by_side(client):
    sphinx = client.get("/api/erosion").json()["presets"][0]
    assert sphinx["trial_losses_mm"] == [100, 300, 1000] and "trial" in sphinx["trial_note"].lower() and "no loss has been measured" in sphinx["trial_note"].lower()
    r = client.post("/api/erosion", json={**SPHINX, "trial_mm": sphinx["trial_losses_mm"]}).json()
    assert r["measured_mm"] is None and r["age"] is None and [t["loss_mm"] for t in r["trials"]] == [100, 300, 1000]
    for t in r["trials"]:
        alone = client.post("/api/erosion", json={**SPHINX, "measured_mm": [t["loss_mm"]] * 2}).json()
        assert [(s["year"], s["fit"], s["inside"]) for s in t["starts"]] == [(s["year"], s["fit"], s["inside"]) for s in alone["starts"]] and t["age"] == alone["age"]
        assert t["favours"] == max(alone["starts"], key=lambda s: s["fit"])["year"]
    lean = [next(s["fit"] for s in t["starts"] if s["year"] == -7000) / next(s["fit"] for s in t["starts"] if s["year"] == -2500) for t in r["trials"]]
    assert lean == pytest.approx([0.82, 1.22, 2.02], abs=0.025)  # the review worked these out from fits rounded to two figures
    assert r["trials"][0]["favours"] == -2500 and r["trials"][2]["favours"] < -5000  # a small loss leans young, a big one old


# ---------------------------------------------------------------- the test record
def test_the_record_says_which_miss_it_gives():
    import statistics

    v = erosion.validate()
    middle = statistics.median(r["times_off"] for r in v["results"])
    assert v["typical_times_off"] == pytest.approx(middle, abs=0.01) and round(v["typical_times_off"], 1) == 3.3 and round(v["all_typical_times_off"], 1) == 2.2
    text = erosion.record()["text"]
    assert "3.3" in text and "2.2" in text and f"all {v['all_total']} field records" in text


# ---------------------------------------------------------------- years and periods
def test_there_is_no_year_0():
    for k, q in (("end_year", {"starts": [{"year": -1000}], "end_year": 0}), ("starts", {"starts": [{"year": 0}]})):
        r = erosion.run({"rate": [50, 50], **q})
        assert any("no year 0" in n and "1 BC" in n for n in r["notes"]), k
    assert erosion.run({"rate": [50, 50], "starts": [{"year": -1000}], "end_year": 0})["end_year"] == -1
    assert erosion.run({"rate": [50, 50], "starts": [{"year": 0}]})["starts"][0]["year"] == -1
    r = erosion.run({"rate": [50, 50], "starts": [{"year": 1000}], "measured_mm": [60, 60], "try_from": 0})
    assert r["curve"][0]["year"] == -1


def test_a_date_in_a_message_reads_like_a_date():
    with pytest.raises(erosion.ErosionError) as e:
        erosion.run({"rate": [50, 50], "starts": [{"year": -2500}], "end_year": -3000.0})
    assert "3000 BC" in str(e.value) and "-3000" not in str(e.value)
    assert [erosion.say_year(y) for y in (-3000.0, -12000, 0, -1, 1925.4)] == ["3000 BC", "12,000 BC", "1 BC", "1 BC", "AD 1925"]


@pytest.mark.parametrize("which", ["exposure", "rain"])
def test_overlapping_periods_are_refused_in_plain_words(which):
    shape = {"low": 0.1, "high": 0.2} if which == "exposure" else {"low": 100, "typical": 200, "high": 300}
    a, b = {"from": -3000, "to": 2026, **shape}, {"from": -1000, "to": -500, **shape}
    for order in ([a, b], [b, a]):
        with pytest.raises(erosion.ErosionError) as e:
            erosion.run({"rate": [50, 50], "starts": [{"year": -3000}], which: order})
        assert "overlap" in str(e.value) and "1000 BC" in str(e.value) and "3000 BC" in str(e.value)
    touching = [{"from": -3000, "to": -1000, **shape}, {"from": -1000, "to": 2026, **shape}]
    assert erosion.run({"rate": [50, 50], "starts": [{"year": -3000}], which: touching}) == {**erosion.run({"rate": [50, 50], "starts": [{"year": -3000}], which: touching})}


def test_no_rain_history_on_file_overlaps():
    for c in erosion.load().climates:
        erosion.run({"rate": [50, 50], "region": c["id"], "starts": [{"year": -9000}]})


@pytest.mark.parametrize("mm", [[1e-200, 1e-200], [1e-300, 1], [5e-4, 5e-4]])
def test_a_vanishing_loss_is_refused_not_a_server_error(client, mm):
    r = client.post("/api/erosion", json={"rate": [10, 20], "starts": [{"year": -2500}], "measured_mm": mm})
    assert r.status_code == 422 and "0.001" in str(r.json()["detail"])
    with pytest.raises(erosion.ErosionError):
        erosion.run({"rate": [10, 20], "starts": [{"year": -2500}], "measured_mm": mm})
    ok = client.post("/api/erosion", json={"rate": [1e-300, 1e-300], "starts": [{"year": -2500}], "measured_mm": [1, 1]})
    assert ok.status_code in (200, 422)


# ---------------------------------------------------------------- one source of truth
def test_the_atlas_and_the_wear_page_give_the_sphinx_one_figure(client):
    atlas = next(x for x in client.get("/api/sites/SITE-Q130958/physical").json()["stones"] if x["id"] == "mokattam_limestone")["wear"]["per_1000_years"]
    page = client.post("/api/erosion", json=SPHINX).json()["rate"]["here_per_1000_years"]
    assert page == atlas


def test_the_same_periods_in_any_order_give_the_same_answer():
    q = copy.deepcopy(SPHINX)
    q["measured_mm"] = [300, 300]
    flipped = {**q, "exposure": q["exposure"][::-1], "starts": q["starts"][::-1]}
    a, b = erosion.run(q), erosion.run({**flipped, "exposure": q["exposure"]})
    assert a["age"] == b["age"] and {s["year"]: s["fit"] for s in a["starts"]} == {s["year"]: s["fit"] for s in b["starts"]}


# ---------------------------------------------------------------- which stone a phrase names
from app import materials  # noqa: E402
from app import skill_checks as sc  # noqa: E402


@pytest.mark.parametrize("text, rock", [
    ("granite beam, Silsila sandstone quarry", "granite"), ("granite beam from a store near the Silsila sandstone quarry", "granite"), ("limestone block beside the Aswan granite quarry", "limestone"),
    ("sandstone temple near the Assiut limestone quarry", "sandstone"), ("basalt paving beside the Aswan pink granite quarry road", "basalt"), ("limestone casing on a granite base", "limestone"),
    ("Silsila sandstone quarry granite beam", "granite"), ("a beam of red granite in the Silsila sandstone quarry", "granite"), ("column (granite), Tura limestone quarry", "granite"),
    ("granodiorite statue at the Mokattam limestone pyramid", "granodiorite"), ("copper chisel for cutting granite", "metal"), ("sarsen lintel near the limestone quarry", "silcrete"),
    ("andesite block from Tiwanaku, next to red sandstone slabs", "andesite"), ("granite-lined limestone passage", "limestone"), ("marble-like limestone", "limestone"), ("limestone, not granite", "limestone"),
    ("quartzite from Gebel Ahmar, stored at Aswan granite quarry", "quartzite"), ("white limestone from the Tura quarry", "limestone"), ("Great Pyramid backing limestone, granite-lined", "limestone"),
    ("dolerite pounder under the granite obelisk", "dolerite"), ("tuff statue on a basalt platform", "tuff"), ("Egyptian alabaster floor over limestone bedrock", "travertine"), ("Preseli bluestone dolerite", "dolerite"),
    ("andesite tuff", "tuff"), ("lintel in granite, sandstone temple", "granite"),
])
def test_the_objects_own_rock_wins(text, rock):
    found = materials.find(text)
    assert found and found["rock"] == rock, found and found["id"]


@pytest.mark.parametrize("text, words", [("granite and limestone", ("granite", "limestone")), ("limestone and granite", ("granite", "limestone")), ("granite or diorite", ("granite", "diorite")), ("blocks from Silsila and Mokattam", ("sandstone", "limestone")), ("gold and copper", ("gold", "copper"))])
def test_two_stones_named_alike_is_a_question_not_a_guess(client, text, words):
    assert materials.find(text) is None and all(w in materials.unsure(text) for w in words)
    r = client.post("/api/erosion", json={"stone": text, "starts": [{"year": 0}]})
    assert r.status_code == 422 and "which" in r.json()["detail"] and all(w in r.json()["detail"] for w in words)
    issues = []
    sc.engineering({"blocks": [{"material": text, "volume_m3": 10}]}, issues)
    assert any("which" in i and words[0] in i for i in issues), issues


@pytest.mark.parametrize("text", ["blocks stored near the granite quarry", "not granite", "granite-like stone", "blocks near Silsila"])
def test_a_stone_that_is_only_nearby_is_not_taken(text):
    assert materials.find(text) is None


def test_a_stone_near_a_granite_quarry_never_gets_granites_density():
    rng, name = sc._stone_density("sandstone block near the Aswan granite quarry", "granite")
    assert "sandstone" in name.lower() and rng[1] < 2.75
    assert sc._stone_density("granite and limestone", "granite") == (None, None)
    assert sc._stone_density("black granite", "granite")[0] == sc.DENSITY_G_CM3["granite"]  # as before


# ---------------------------------------------------------------- tiles say what kind of figure they hold
def test_every_tile_with_a_figure_says_whether_it_was_measured_or_calculated():
    from app import measurements

    kinds = {(p["id"], d["id"], c["part"]): c.get("kind") for p in measurements.load().places for d in p.get("differences", []) for c in d["cells"] if c.get("lo") is not None}
    assert set(kinds.values()) <= {"measured", "calculated", "claimed"}
    assert {k[0] for k, v in kinds.items() if v == "calculated"} == {"cappadocia-rock-cut-spaces"}  # Odeon model output, never checked on site
    assert kinds["great-pyramid-of-khufu", "d1", "Subterranean Chamber"] == kinds["maeshowe", "sound-4", "Maeshowe"] == "measured"


def test_a_kind_given_in_the_file_is_kept():
    from app import measurements

    place = {"parts": [{"part": "Room 1", "results": [{"kind": "measured", "hz": [100]}]}]}
    assert measurements.kind_of(place, {"part": "Room 1", "lo": 100, "hi": 100, "kind": "claimed"}) == "claimed"
    assert measurements.kind_of(place, {"part": "Room 1", "lo": 100, "hi": 100}) == "measured"
    place["parts"][0]["results"][0]["kind"] = "calculated"
    assert measurements.kind_of(place, {"part": "Room 1", "lo": 100, "hi": 100}) == "calculated"


# ---------------------------------------------------------------- the README
def test_the_readme_carries_the_models_own_wear_figures():
    from pathlib import Path

    readme = "".join((Path(__file__).resolve().parents[2] / p).read_text(encoding="utf-8") for p in ("README.md", "docs/REFERENCE.md"))
    v = erosion.load().validation
    assert f"a typical miss is a factor of {v['typical_times_off']:.1f} for the {v['total']} structures of known age ({v['all_typical_times_off']:.1f} over all {v['all_total']} field records)" in readme
    trials = erosion.run({**SPHINX, "trial_mm": list(erosion.TRIAL_LOSSES)})["trials"]
    fit = lambda t, y: next(s["fit"] for s in t["starts"] if s["year"] == y)  # noqa: E731
    lean = [f"{fit(t, -7000) / fit(t, -2500):.2f}" for t in trials]
    assert f"{lean[0]}, {lean[1]} and {lean[2]} times as well as 2500 BC at 100, 300 and 1,000 mm" in readme
    assert "between 150 and 200 mm" in readme and "No loss has been measured at the Sphinx" in readme and f"{erosion.CUT:.0%}" in readme
    leans = [fit(t, -7000) / fit(t, -2500) for t in erosion.run({**SPHINX, "trial_mm": [150, 200]})["trials"]]
    assert leans[0] < 1 < leans[1]
