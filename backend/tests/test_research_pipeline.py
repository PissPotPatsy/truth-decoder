"""The five archaeology skills filed on atlas records: the app's own figures, the seven-phase pipeline, and the site brief."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import skills
from app.config import Settings
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.main import create_app
from tests.test_skill_checks import GIZA

PYRAMID, ANTIKYTHERA, NEWGRANGE, GOBEKLI = "SITE-Q37200", "OBJ-Q182324", "SITE-Q339503", "SITE-Q214944"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def c(tmp_path):
    settings = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake", "sites_seed": "curated",
                                            "sites_refresh_days": 0, "subjects_check_days": 0})
    with TestClient(create_app(settings=settings, llm=FakeLLM(), embedder=HashEmbedder())) as client:
        yield client


def fenced(obj, title="## Dossier"):
    return f"{title}\n\nThe report in prose.\n\n```json\n{json.dumps(obj)}\n```"


def test_every_new_skill_is_registered_with_its_phase():
    for name in skills.SITE_SKILLS:
        assert name in skills.FILING_SKILLS and skills.SKILLS[name]["title"] and any("/api/sites/{id}/brief.json" in r for r in skills.SKILLS[name]["reads"])
    assert [skills.SKILLS[s].get("phase") for s in skills.SITE_SKILLS] == [None, 1, 2, 3, 4, 5]


def test_dossier_filed_on_a_site_runs_every_phase_with_the_sites_latitude(c):
    g = {**GIZA, "archaeoastronomy": {k: v for k, v in GIZA["archaeoastronomy"].items() if k != "target"}}  # no latitude given
    r = c.post("/api/analyses", json={"skill": "archaeological-intelligence-orchestrator", "site_id": PYRAMID, "text": fenced(g)})
    assert r.status_code == 201, r.text
    a = r.json()
    assert [x["kind"] for x in a["engine_checks"]] == ["dossier", "weathering", "engineering", "archaeometry", "alignment", "symbols", "scorecard"]
    row = next(x for x in a["engine_checks"] if x["kind"] == "alignment")["result"]["rows"][0]
    assert row["star"] == "Alnitak" and row["at_years"][0]["year_label"] == "2560 BC"  # recomputed at Giza's latitude
    assert a["site_id"] == PYRAMID and a["report"].startswith("## Dossier")
    d = c.get(f"/api/sites/{PYRAMID}").json()
    assert d["analyses"][0]["id"] == a["id"] and [p["status"] for p in d["pipeline"]] == ["in_dossier"] * 7
    assert c.get("/api/analyses", params={"site_id": PYRAMID}).json()[0]["id"] == a["id"]


def test_a_dossier_without_an_id_is_filed_on_the_record_it_names(c):
    named = c.post("/api/analyses", json={"skill": "archaeological-intelligence-orchestrator",
                                          "text": json.dumps({**GIZA, "site_or_artifact_id": "Great Pyramid of Giza"})}).json()
    assert named["site_id"] == PYRAMID and "Filed on Great Pyramid of Giza" in named["issues"][-1]
    by_id = c.post("/api/analyses", json={"skill": "archaeological-intelligence-orchestrator",
                                          "text": json.dumps({**GIZA, "site_or_artifact_id": f"Antikythera mechanism ({ANTIKYTHERA})"})}).json()
    assert by_id["site_id"] == ANTIKYTHERA
    vague = c.post("/api/analyses", json={"skill": "archaeological-intelligence-orchestrator",
                                          "text": json.dumps({**GIZA, "site_or_artifact_id": "Some pyramid somewhere"})}).json()
    assert vague["site_id"] is None  # no near-match guessing


def test_specialists_file_on_records_and_fill_the_pipeline(c):
    eng = c.post("/api/analyses", json={"skill": "megalithic-engineering-calculator", "site_id": PYRAMID,
                                        "text": fenced({"blocks": [{"label": "Beam", "mass_t": 70, "surface": "wet mud", "claimed_crew": 200}]})}).json()
    blk = next(x for x in eng["engine_checks"] if x["kind"] == "engineering")["result"]["blocks"][0]
    assert blk["computed"]["crew"] == [516, 1145] and blk["claimed"]["claimed_crew"]["flagged"]
    vase = c.post("/api/analyses", json={"skill": "anomalous-archaeometry-analyzer", "site_id": ANTIKYTHERA,
                                         "text": fenced({"metrology": {"runout_mm": 0.02, "instrument": "iPhone photogrammetry app"}})}).json()
    m = next(x for x in vase["engine_checks"] if x["kind"] == "archaeometry")["result"]["metrology"]
    assert m["consumer_instrument"] is True
    sym = c.post("/api/analyses", json={"skill": "universal-symbol-tracer", "text": json.dumps({"symbol_id": "spiral", "global_occurrences": [
        {"site": "Newgrange", "date": "3200 BC"}, {"site": "Göbekli Tepe", "date": "9500 BC"}, {"site": "Nowhere-ville", "date": "AD 100"}]})}).json()
    res = next(x for x in sym["engine_checks"] if x["kind"] == "symbols")["result"]
    assert {x["site_id"] for x in res["sites_matched"]} == {NEWGRANGE, GOBEKLI} and res["sites_unmatched"] == ["Nowhere-ville"]
    assert res["earliest"]["year_label"] == "9500 BC"
    phases = {p["n"]: p for p in c.get(f"/api/sites/{PYRAMID}").json()["pipeline"]}
    assert phases[2]["status"] == "filed" and phases[2]["analysis_ids"] == [eng["id"]] and phases[1]["status"] == "open"
    assert "geological-weathering-evaluator" in phases[1]["request"] and f"/api/sites/{PYRAMID}/brief.json" in phases[1]["request"]
    assert phases[4]["hint"] and "orientation" in phases[4]["hint"]
    prose = c.post("/api/analyses", json={"skill": "geological-weathering-evaluator", "site_id": PYRAMID, "text": "Only prose here."}).json()
    assert prose["engine_checks"] == [] and "No JSON block" in prose["issues"][0]
    assert c.post("/api/analyses", json={"skill": "megalithic-engineering-calculator", "site_id": "SITE-NOPE", "text": "x" * 20}).status_code == 422


def test_site_brief_has_what_a_research_skill_needs(c):
    b = c.get(f"/api/sites/{PYRAMID}/brief.json").json()
    assert b["record"]["name"] == "Great Pyramid of Giza" and b["record"]["mainstream_date"] and b["record"]["alternative_dates"]
    assert [p["n"] for p in b["pipeline"]] == [1, 2, 3, 4, 5, 6, 7] and all(p["request"] for p in b["pipeline"])
    assert b["sky"]["lat"] and any("orientation" in e for e in b["sky"]["endpoints"])
    assert b["file_back"]["body"]["site_id"] == PYRAMID and "never changes" in b["reading_guide"]["verdicts"]
    assert b["archive"]["anomalies"] and "equal care" in b["reading_guide"]["parity"]
    o = c.get(f"/api/sites/{ANTIKYTHERA}/brief.json").json()
    assert o["record"]["category"] == "object" and o["record"]["held_at"] and "object OBJ-Q182324" in o["pipeline"][2]["request"]


def test_skill_files_keep_the_original_text_and_explain_the_app():
    uploads = {"archaeological-intelligence-orchestrator", "megalithic-engineering-calculator", "geological-weathering-evaluator",
               "anomalous-archaeometry-analyzer", "universal-symbol-tracer"}
    for name in uploads:
        text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        assert text.startswith(f"---\nname: {name}\n") and "## Working with Truth-Decoder" in text and "/api/sites/{id}/brief.json" in text
    for script in ("install.sh", "install.ps1"):
        body = (ROOT / "skills" / script).read_text(encoding="utf-8")
        assert all(n in body for n in uploads)
