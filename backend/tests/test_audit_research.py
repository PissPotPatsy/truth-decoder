"""Facts in the gold set corrected in the December 2026 source check, and evidence added on both sides."""
import json
import re
from pathlib import Path

import pytest

GOLD = json.loads((Path(__file__).parents[1] / "seed" / "gold_set.json").read_text(encoding="utf-8"))
SRC = {s["source_id"]: s for s in GOLD["sources"]}
CLM = {c["claim_id"]: c for c in GOLD["claims"]}
EV = {e["evidence_id"]: e for e in GOLD["evidence"]}
ANOM = {a["anomaly_id"]: a for a in GOLD["anomalies"]}

# The December 2026 pass added evidence and left every verdict for the owner, who re-graded these on 26 December 2026.
GRADES = {
    "CLM-SPHINX-001": ("plausible_contested", 0.5), "CLM-ORTH-SPHINX": ("plausible_contested", 0.5),
    "CLM-YDIH-001": ("plausible_contested", 0.55), "CLM-ORTH-YD": ("plausible_contested", 0.55),
    "CLM-GT43-001": ("speculative", 0.6), "CLM-ORTH-GT43": ("speculative", 0.6),
    "CLM-VASES-001": ("plausible_contested", 0.55), "CLM-ORTH-VASES": ("plausible_contested", 0.55),
    "CLM-PSI-GANZ": ("plausible_contested", 0.65), "CLM-ORTH-GANZ": ("speculative", 0.65),
    "CLM-STARE-001": ("plausible_contested", 0.55), "CLM-ORTH-STARE": ("plausible_contested", 0.55),
    "CLM-PSI-PRECOG": ("contradicted", 0.8), "CLM-DMT-PINEAL": ("unsupported", 0.75),
    "CLM-KYKEON-001": ("speculative", 0.7), "CLM-STONEDAPE-001": ("speculative", 0.6),
    "CLM-GIZA-SAR-001": ("unsupported", 0.8), "CLM-EGRAV-001": ("contradicted", 0.8),
}


def sources_for(claim_id, stance):
    return {e["source_id"] for e in GOLD["evidence"] if e["claim_id"] == claim_id and e["stance"] == stance}


@pytest.mark.parametrize("claim_id", GRADES)
def test_grades_are_the_ones_the_owner_chose(claim_id):
    g = CLM[claim_id]["gold"]
    assert (g["grade"], g["confidence"]) == GRADES[claim_id]


def test_monte_verde_shows_the_dispute_and_the_rebuttal():
    a = ANOM["ANOM-MONTE-VERDE"]
    assert a["status"] == "disputed_observation"
    dois = {SRC[s].get("doi") for s in a["source_ids"]}
    assert {"10.1126/science.adw9217", "10.1080/20555563.2026.2699017", "10.1080/20555563.2026.2699013"} <= dois


@pytest.mark.parametrize("claim_id, supports, refutes", [
    ("CLM-PSI-GANZ", {"S-tressoldi-storm-ganzfeld", "S-bierman-2026"}, set()),
    ("CLM-ORTH-GANZ", set(), {"S-tressoldi-storm-ganzfeld", "S-bierman-2026"}),
    ("CLM-STARE-001", {"S-schmidt-2004"}, set()),
    ("CLM-ORTH-STARE", set(), {"S-schmidt-2004"}),
    ("CLM-PSI-PRECOG", {"S-bem-2015"}, set()),
    ("CLM-DMT-PINEAL", {"S-barker-2013"}, set()),
    ("CLM-KYKEON-001", {"S-antonopoulos-2026"}, set()),
    ("CLM-YDIH-001", {"S-petaev-2013", "S-moore-2017", "S-sweatman-2024-reply"}, {"S-green-2025", "S-ro-2026", "S-nana-yobo-2026"}),
    ("CLM-ORTH-YD", set(), {"S-petaev-2013", "S-moore-2017"}),
    ("CLM-SPHINX-001", {"S-dobecki-schoch-1992"}, set()),
    ("CLM-ORTH-SPHINX", {"S-liritzis-2015"}, {"S-dobecki-schoch-1992"}),
    ("CLM-GT43-001", {"S-sweatman-2024"}, {"S-vaatainen-2026"}),
    ("CLM-ORTH-GT43", {"S-vaatainen-2026"}, {"S-sweatman-2024"}),
    ("CLM-VASES-001", set(), {"S-zhang-2026"}),
    ("CLM-ORTH-VASES", {"S-zhang-2026"}, set()),
    ("CLM-STONEDAPE-001", {"S-arce-winkelman-2021"}, set()),
    ("CLM-GIZA-SAR-001", set(), {"S-foreman-2026"}),
])
def test_evidence_added_on_both_sides(claim_id, supports, refutes):
    assert supports <= sources_for(claim_id, "supports")
    assert refutes <= sources_for(claim_id, "refutes")


def test_evidence_types_follow_one_standard():
    # What the item is, not where it appeared: an experiment is a measurement, a caption that cites a paper is an
    # argument, and working from someone else's scan is analysis.
    assert EV["EV-egrav-tajmar"]["evidence_type"] == "measurement"
    assert {EV[i]["evidence_type"] for i in ("EV-richat-nasa", "EV-ori-nasa")} == {"argument"}
    assert {EV[i]["evidence_type"] for i in ("EV-vases-qvist", "EV-ov-qvist")} == {"analysis"}
    assert EV["EV-ape-guerra"]["stance"] == "context"  # silence isn't refutation


def test_the_radar_paper_is_not_said_to_contradict_itself():
    assert EV["EV-sar-2022"]["checks"] == {"retracted": True}


def test_corrected_citations():
    assert SRC["S-moore-2026"]["authors"][0] == "Christopher R. Moore"
    assert SRC["S-moore-2026"]["doi"] == "10.14293/aci.2026.0001"
    assert "John Anthony West" in SRC["S-schoch-1991"]["authors"]
    assert SRC["S-juan-tresserras-1997"]["year"] == 2002
    assert SRC["S-heiser"]["url"].endswith("nibirunew.pdf")
    assert SRC["S-colwell-2000"]["doi"] == "10.1348/000712600161682"


def test_shaft_check_uses_the_measured_angles():
    values = [t["value"] for t in ANOM["ANOM-PYRAMID-SHAFTS"]["checks"][0]["targets"]]
    assert values == [45.0, 39.6, 32.6, 39.1]


def test_no_source_is_listed_twice():
    dois = [s["doi"].lower() for s in GOLD["sources"] if s.get("doi")]
    assert len(dois) == len(set(dois))
    cited = {e["source_id"] for e in GOLD["evidence"]} | {s for a in GOLD["anomalies"] for s in a["source_ids"]}
    assert set(SRC) <= cited


def test_rationales_only_cite_their_own_evidence():
    # A claim derived from another's text may also cite the evidence about that text.
    shared = {"CLM-THOTH-003": "CLM-THOTH-001"}
    for c in GOLD["claims"]:
        for ev_id in re.findall(r"\[(EV-[^\]]+)\]", c["gold"]["rationale"]):
            assert EV[ev_id]["claim_id"] in {c["claim_id"], shared.get(c["claim_id"])}, (c["claim_id"], ev_id)


def test_wording_people_see():
    assert "per spec" not in json.dumps([GOLD["claims"], GOLD["anomalies"]])


# Alternative claims are shown with their own side's published case, not only what others say about them.
OWN_SIDE = ["CLM-RICHAT-001", "CLM-THOTH-001", "CLM-THOTH-003", "CLM-KYB-001", "CLM-STARGATE-EFF", "CLM-HOFF-HERM",
            "CLM-FBT-001", "CLM-BABALON-EFF", "CLM-ENOCH-SRC"]


@pytest.mark.parametrize("claim_id", OWN_SIDE + [c["claim_id"] for c in GOLD["claims"] if c["stance"] == "alternative"])
def test_every_alternative_claim_has_its_own_sides_case(claim_id):
    own = [e for e in GOLD["evidence"] if e["claim_id"] == claim_id and e["stance"] == "supports"
           and SRC[e["source_id"]]["layer"] in ("advocate", "primary")]
    assert own, claim_id
    if claim_id in OWN_SIDE:
        assert any(SRC[e["source_id"]]["layer"] == "advocate" for e in own), claim_id


def test_no_dismissive_wording_in_our_own_text():
    ours = [e["summary"] for e in GOLD["evidence"]] + [c["gold"]["rationale"] for c in GOLD["claims"]]
    ours += [x["note"] for x in GOLD["lexicon"]] + [a["status_note"] for a in GOLD["anomalies"]]
    for text in ours:
        assert not re.search(r"debunk|pseudo-?(science|hist|arch)|crackpot|hoax|sounding scientific", text, re.I), text


@pytest.mark.parametrize("claim_id, cited", [
    ("CLM-KYB-001", ["EV-kyb-horowitz"]),
    ("CLM-STARGATE-EFF", ["EV-sg-puthoff", "EV-sg-may", "EV-sg-tressoldi"]),
    ("CLM-DMT-PINEAL", ["EV-dmt-barker"]),
    ("CLM-HOFF-HERM", ["EV-hoff-realism"]),
    ("CLM-VASES-001", ["EV-vases-danville", "EV-vases-zhang"]),
    ("CLM-GT43-001", ["EV-gt43-vaatainen"]),
    ("CLM-GIZA-SAR-001", ["EV-sar-foreman"]),
    ("CLM-FBT-001", ["EV-fbt-mattes"]),
    ("CLM-ORTH-VASES", ["EV-ov-danville"]),
    ("CLM-PSI-GANZ", ["EV-ganz-tressoldi", "EV-ganz-bierman"]),
    ("CLM-ORTH-GANZ", ["EV-oga-tressoldi", "EV-oga-bierman"]),
])
def test_rationales_cite_the_best_evidence_on_each_side(claim_id, cited):
    for ev_id in cited:
        assert f"[{ev_id}]" in CLM[claim_id]["gold"]["rationale"], ev_id


@pytest.mark.parametrize("claim_id", [c["claim_id"] for c in GOLD["claims"]
                                      if c["claim_type"] != "metaphysical" and c["stance"] != "neutral"])
def test_rationales_give_both_sides_when_both_are_on_file(claim_id):
    cited = set(re.findall(r"\[(EV-[^\]]+)\]", CLM[claim_id]["gold"]["rationale"]))
    for stance in ("supports", "refutes"):
        filed = {e["evidence_id"] for e in GOLD["evidence"] if e["claim_id"] == claim_id and e["stance"] == stance}
        assert not filed or cited & filed, stance


def test_no_source_is_retracted_without_a_flag():
    for s in GOLD["sources"]:
        if "retracted" in s["title"].lower():
            assert s.get("is_retracted"), s["source_id"]
