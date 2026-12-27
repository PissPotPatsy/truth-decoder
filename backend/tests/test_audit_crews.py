"""Crews, copper and drill grooves: damp sand isn't mud, a known trial comes out right, and working values say they are assumed."""
import pytest

from app import skill_checks as sc


def _blocks(*blocks):
    issues = []
    _, checks = sc.engineering({"blocks": list(blocks)}, issues)
    return checks[0]["result"], issues


@pytest.mark.parametrize("surface", ["wet sand", "Wetted sand", "damp sand track", "sledge on moist desert sand", "sand, wetted ahead of the sledge", "wood on wet sand"])
def test_damp_sand_has_its_own_friction(surface):
    r, issues = _blocks({"label": "Block", "mass_t": 60, "surface": surface})
    b = r["blocks"][0]
    assert b["inputs"]["mu"] == [0.3, 0.4] and "damp sand" in b["inputs"]["mu_source"]
    assert b["computed"]["crew"] == [883, 1570] and issues == []
    assert any("Fall" in a and "2014" in a for a in b["assumed"])


@pytest.mark.parametrize("surface, mu", [("wet mud", [0.15, 0.25]), ("wetted mud over sand", [0.15, 0.25]), ("silt", [0.15, 0.25]), ("wet clay", [0.15, 0.25]), ("dry sand", [0.35, 0.5]),
                                         ("sand", [0.35, 0.5]), ("unwetted sand", [0.35, 0.5]), ("sand, not wetted", [0.35, 0.5]), ("rollers on wet sand", [0.05, 0.1]), ("wooden track", [0.05, 0.1])])
def test_other_surfaces_keep_theirs(surface, mu):
    r, _ = _blocks({"label": "Block", "mass_t": 60, "surface": surface})
    assert r["blocks"][0]["inputs"]["mu"] == mu


def test_a_mu_for_damp_sand_is_checked_against_damp_sand():
    r, issues = _blocks({"label": "Block", "mass_t": 60, "surface": "wet sand", "mu": 0.35})
    assert r["blocks"][0]["claimed"]["mu"]["status"] == "within" and issues == []


STONEHENGE = {"label": "Stonehenge trial, 1994", "mass_t": 40, "incline": "1 in 20", "surface": "greased timber rails", "mu": 0.05, "claimed_crew": 130}


def test_the_1994_stonehenge_trial_is_not_called_impossible():
    """130 people moved 40 t up 1 in 20 on greased rails (Richards and Whitby 1997)."""
    r, issues = _blocks(STONEHENGE)
    b = r["blocks"][0]
    assert b["computed"]["crew"] == [196, 262] and b["computed"]["crew_short_pull"] == [131, 131]
    c = b["claimed"]["claimed_crew"]
    assert not c["flagged"] and c["status"] == "short pull" and "300 N" in c["note"]
    assert issues == []
    assert "isn't independent proof" in " ".join(r["assumptions"])


def test_a_crew_too_small_even_for_a_short_pull_is_still_flagged():
    _, issues = _blocks({**STONEHENGE, "claimed_crew": 60})
    assert any("claimed_crew 60 is 69% below" in i for i in issues)
    _, issues = _blocks({**STONEHENGE, "claimed_crew": 110})
    assert any("claimed_crew 110" in i for i in issues)  # 16% short even at 300 N each
    # A pull the skill gives itself is the one that counts.
    r, issues = _blocks({**STONEHENGE, "pull_per_person_n": 200})
    assert r["blocks"][0]["computed"]["crew_short_pull"] is None and issues


def test_working_values_are_called_assumed():
    r, issues = _blocks({"label": "Block", "mass_t": 10, "surface": "wet mud", "granite_removed_cm3": 100000, "claimed_copper_loss_kg": 100, "claimed_charcoal_kg": 7000})
    b = r["blocks"][0]
    said = " ".join(b["assumed"])
    assert "friction 0.15 to 0.25" in said and "150 to 200 N" in said and "3.7 to 4.7" in said and "15 to 20 kg" in said and "no source" in said
    assert "5.8" in said and "20 to 40" in said  # the sourced figures that sit beside them
    assert any("assumed range" in i and "claimed_copper_loss_kg" in i for i in issues)
    assert not any("charcoal" in i for i in issues)  # 7,000 kg is inside what 20 to 40 kg per kg gives
    text = " ".join(r["assumptions"])
    assert "working value" in text and "3.7" in text


def test_copper_on_its_own_carries_its_assumptions_too():
    issues = []
    _, checks = sc.engineering({"tool_wear": {"granite_removed_cm3": 47000}}, issues)
    assert any("no source" in a for a in checks[0]["result"]["tool_wear"]["assumed"])


def test_a_wide_spiral_is_a_flag_not_a_finding():
    issues = []
    _, checks = sc.archaeometry({"metrology": {"striation_pitch_mm_per_rev": 2, "instrument": "microscope", "calibrated": True}}, issues)
    flag = next(f for f in checks[0]["result"]["metrology"]["flags"] if "mm" in f and "turn" in f)
    assert "screening flag, not a finding" in flag and "Dunn" in flag and "power feed" in flag


def test_stone_lookup_wear_and_crews_agree():
    r, issues = _blocks({"label": "Pyramid block", "volume_m3": 1, "material": "Giza limestone", "surface": "wet sand"}, {"label": "Silsila block", "volume_m3": 1, "material": "Silsila sandstone", "surface": "dry sand"})
    giza, silsila = r["blocks"]
    assert "published tests" in " ".join(giza["assumed"]) and giza["inputs"]["mu"] == [0.3, 0.4]
    assert silsila["inputs"]["mu"] == [0.35, 0.5]  # the "sand" in sandstone is the stone, not the ground
    for b in (giza, silsila):
        m = b["computed"]["mass_t"] * 1000 * 9.81
        lo, hi = b["inputs"]["mu"]
        assert b["computed"]["force_n"] == pytest.approx([m * lo, m * hi], rel=1e-4)
    assert issues == []
