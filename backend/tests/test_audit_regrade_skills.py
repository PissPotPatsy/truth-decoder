"""The two new skills, the verifier's fair-test rules, and the reworded runout flag."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import skill_checks, skills
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
NEW = ("fair-test-planner", "suppression-claim-investigator")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def _text(path):
    return (ROOT / path).read_text(encoding="utf-8")


@pytest.mark.parametrize("skill", NEW)
def test_a_new_skill_can_be_filed_on_a_claim_and_kept_whole(client, skill):
    body = {"skill": skill, "claim_id": "CLM-KYB-001", "text": "# The plan\n\n1. **Claim**: in its strongest form.\n\n| Step | Status |\n|---|---|\n| 1 | claimed |"}
    r = client.post("/api/analyses", json=body)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["skill"] == skill and a["issues"] == [] and "| 1 | claimed |" in a["report"]
    listed = client.get("/api/skills").json()["skills"]
    assert listed[skill]["analyses"] == 1 and listed[skill]["title"] and listed[skill]["files"]


@pytest.mark.parametrize("skill", NEW)
def test_json_in_a_text_skill_is_kept_too(client, skill):
    text = 'The plan.\n\n```json\n{"pass_mark": 0.01, "tries": 3}\n```'
    a = client.post("/api/analyses", json={"skill": skill, "anomaly_id": "ANOM-STARING", "text": text}).json()
    assert a["payload"]["pass_mark"] == 0.01 and a["issues"] == []


def test_every_skill_is_shipped_installed_described_and_in_the_contract():
    names = set(skills.SKILLS)
    assert set(NEW) <= names
    assert {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")} == names
    assert set(json.loads(_text("docs/contracts/analysis.schema.json"))["properties"]["skill"]["enum"]) == set(skills.FILING_SKILLS)
    for path in ("skills/install.sh", "skills/install.ps1", "skills/README.md", "docs/REFERENCE.md", "frontend/app.js"):
        assert [n for n in names if n not in _text(path)] == [], path
    prompts = _text("frontend/app.js").split("const SKILL_PROMPTS = {")[1].split("\n};")[0]
    assert set(re.findall(r'^  "([a-z-]+)":', prompts, re.M)) == names


def test_no_page_still_says_nine_skills():
    for path in ("skills/install.sh", "skills/install.ps1", "skills/README.md", "README.md", "docs/REFERENCE.md", "frontend/app.js"):
        assert not re.search(r"\b(?:all )?nine\b(?= (?:agent )?skills| into both)", _text(path), re.I), path


def test_the_verifier_puts_every_match_to_a_test_it_could_fail():
    s = _text("skills/archaeoastronomy-verifier/SKILL.md")
    assert "Reject Coincidence" not in s and "at the alternative epoch.\n" not in s
    for words in ("Give Every Match a Test It Could Fail", "at BOTH epochs", "4. Fair Test: do this for either side's claim.", "5. Verdict:", "at most 8 alignments"):
        assert words in s, words


def test_low_runout_is_a_flag_for_a_closer_look_not_a_finding():
    issues: list = []
    _, checks = skill_checks.archaeometry({"metrology": {"runout_mm": 0.02, "instrument": "CMM", "calibrated": True}}, issues)
    flag = next(f for f in checks[0]["result"]["metrology"]["flags"] if f.startswith("Runout"))
    assert "machine-guided" not in flag
    assert "screening" in flag and "controls" in flag


def test_the_grand_canyon_example_sends_questions_where_they_are_answered():
    s = _text("skills/suppression-claim-investigator/SKILL.md").split("## Worked Example")[1].split("## Output")[0]
    nxt = s.split("Next check:")[1]
    assert "National Anthropological Archives" in nxt and "National Museum of Natural History" in nxt
    assert "transaction papers" in nxt  # what the request policy, SD 807, does cover
    assert "12 March" in s and "15 units that had a plan" in s.replace("Smithsonian ", "")
