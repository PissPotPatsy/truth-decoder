"""Release 3.5: the skills speak the erosion API's own language, the documents' counts are the data's own, and the
rain data's licence is on record."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import ErosionIn, create_app

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "backend" / "seed"


def _text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def _json(path):
    return json.loads((SEED / path).read_text(encoding="utf-8"))


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


# ---------------------------------------------------------------- the skills
def _wear_part():
    s = _text("skills/geological-weathering-evaluator/SKILL.md")
    return s.split("- **Wear and age.**")[1].split("\n- **")[0]


def test_the_weathering_skills_example_question_is_one_the_app_answers(client):
    example = json.loads(re.search(r"for example `(\{.*?\})`\. Years BC", _wear_part())[1])
    r = client.post("/api/erosion", json=example)
    assert r.status_code == 200, r.text
    got = r.json()
    assert {s["side"] for s in got["starts"]} == {"alternative", "mainstream"}
    assert [t["loss_mm"] for t in got["trials"]] == [100, 300, 1000]  # nobody has measured the Sphinx's loss, so the example gives trial losses
    assert "measured_mm" not in example


def test_every_erosion_field_the_weathering_skill_names_exists(client):
    part = _wear_part()
    sent = {"rate_class", "stone", "rate", "region", "rain", "process", "runoff", "buried_share", "exposure", "starts", "measured_mm", "trial_mm", "end_year"}
    assert sent <= set(ErosionIn.model_fields)
    assert [f for f in sent if f"`{f}`" not in part and f'"{f}"' not in part] == []
    body = {"rate_class": "soft_limestone", "region": "giza", "starts": [{"year": -2500}], "trial_mm": [100], "measured_mm": [90, 110]}
    got = client.post("/api/erosion", json=body).json()
    for field in ("range_rule", "age", "trials", "notes", "cannot_settle"):
        assert f"`{field}" in part and field in got, field
    assert "`validation.text`" in part and got["validation"]["text"]
    for field in ("loss_mm", "fit", "inside"):
        assert f"`{field}`" in part and field in got["starts"][0], field
    assert {"starts", "favours", "age"} <= set(got["trials"][0])


def test_no_skill_reads_precision_or_a_depth_gap_as_proof():
    lathe, rock = _text("skills/anomalous-archaeometry-analyzer/SKILL.md"), _text("skills/geological-weathering-evaluator/SKILL.md")
    assert "indicates machine-guided" not in lathe and "screening mark" in lathe and "three control groups" in lathe and "what A, B and C each predicted" in lathe
    assert "falsify single-phase" not in rock and "stone of KNOWN age" in rock and "break-even" in rock and "made-up numbers" in rock


# ---------------------------------------------------------------- the documents
def test_the_documents_count_what_is_there():
    readme, roadmap = _text("README.md") + _text("docs/REFERENCE.md"), _text("ROADMAP.md")
    gold, library, sites = _json("gold_set.json"), _json("library.json"), _json("sites/curated.json")["records"]
    places = [s for s in sites if s.get("category") != "object"]
    objects = [s for s in sites if s.get("category") == "object"]
    side = lambda k: sum(w["side"] == k for w in library["works"])  # noqa: E731
    n = lambda x: f"{x:,}"  # noqa: E731
    assert f"{n(len(library['works']))} works by {len(library['people'])} people ({side('alternative')} alternative, {side('mainstream')} mainstream, {side('neutral')} that take no side), and {len(library['claims'])} claims" in readme
    assert f"{len(places)} are researched in depth, {sum(bool(s.get('alternative_dates')) for s in places)} of those with published alternative dates" in readme
    assert f"{len(objects)} are researched" in readme
    judged = [c for c in gold["claims"] if c["gold"]["grade"] not in ("untestable", "fabricated_provenance")]
    assert f"a full `eval_gold` run takes {3 * len(judged)}." in readme
    moved = [ch for c in gold["claims"] for ch in c["gold"].get("changes", []) if ch["at"] == "2026-12-26"]
    grades = sum(ch["from"]["grade"] != ch["to"]["grade"] for ch in moved)
    assert f"{len(gold['claims'])} claims, {len(gold['sources'])} sources and {len(gold['evidence'])} pieces of evidence" in readme
    assert f"On {len(moved)} claims the owner changed the grade ({grades}) or only the confidence ({len(moved) - grades})" in readme
    smithsonian = [c for c in gold["claims"] if "-SI-" in c["claim_id"]]
    rivals = sum(c["stance"] == "orthodox" for c in smithsonian)
    assert (len(smithsonian) - rivals, rivals) == (9, 4)
    assert "nine claims" in readme.lower() and "four rival accounts" in readme and "Release 3.5 (this release)" in roadmap


def test_the_rain_datas_licence_is_on_record():
    kept = _json("physical/erosion.json")["about"]["climate_source"]["licence"]
    assert kept.startswith("CC BY-SA")
    notices, record = _text("THIRD_PARTY_NOTICES.md"), _text("docs/adr/ADR-011-rain-data-licence.md")
    assert "This project treats them as CC BY-SA" in notices and "ADR-011" in notices
    assert "treated as CC BY-SA" in record and "10.16904/envidat.211" in record


def test_no_address_or_chat_link_is_in_the_shipped_text():
    for path in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "skills").rglob("*.md"), *(ROOT / "frontend").glob("*.*")]:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"claude\.ai/(?:code/session|chat)|[\w.+-]+@(?:gmail|outlook|hotmail|yahoo|icloud|proton)\w*\.\w+", text), path


def test_skills_list_the_source_kinds_the_app_takes_and_their_examples_file_cleanly(client):
    from app import grades, skills

    for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        for part in re.findall(r'"kind": ("replication".*?), "layer"', text):
            assert re.findall(r'"(\w+)"', part) == list(grades.KINDS), path
        examples = re.findall(r"```json\n(.*?)\n```", text, re.S)
        if path.parent.name in skills.FILING_SKILLS and examples:
            body = {"skill": path.parent.name, "claim_id": "CLM-SPHINX-001", "text": f"Report.\n\n```json\n{examples[-1]}\n```"}
            r = client.post("/api/analyses", json=body)
            assert r.status_code == 201 and r.json()["issues"] == [], (path.parent.name, r.json())


def test_the_engineering_skill_says_what_damp_sand_means():
    text = _text("skills/megalithic-engineering-calculator/SKILL.md")
    assert '"Wet sand" and "damp sand" mean 0.3 to 0.4' in text and "crew_short_pull" in text and "assumed" in text
