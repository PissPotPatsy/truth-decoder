"""Working alongside agent skills: briefs out, analyses in, the archive graph, and the app's own recomputation."""
import json
from pathlib import Path

import pytest

from app import skills
from tests.test_api import _client

CONTRACTS = Path(__file__).resolve().parents[2] / "docs" / "contracts"

DECODER_OUTPUT = """# The Emerald Tablet

## 1. Source and context
The Latin Tabula Smaragdina first appears in Arabic sources...

## 5. Graph
```json
{"threat_level": 3,
 "nodes": [{"id": "tablet", "label": "Emerald Tablet", "weight": 9, "threat_level": 2, "group": "text"},
           {"id": "balinas", "label": "Balinas (pseudo-Apollonius)", "weight": 6},
           {"id": "as-above", "label": "As above, so below", "weight": 12, "threat_level": 8}],
 "edges": [{"source": "balinas", "target": "tablet", "label": "attributed", "directionality": true},
           {"source": "tablet", "target": "as-above", "weight": 5, "directionality": "bidirectional"},
           {"source": "tablet", "target": "ghost"}]}
```
"""

MEMETIC_OUTPUT = """1. **Original Isolate**: The Kybalion's seven principles claim descent from Hermes Trismegistus.
2. **Transmission Vectors**: 1908 Yogi Publication Society; New Thought magazines; 2006 The Secret; TikTok.
3. **Modern Presentation**: Manifestation content built on the 'Principle of Vibration'.
4. **Inoculation Strategy**: Read the 1908 text beside the Corpus Hermeticum and note which principles appear in neither."""


def test_split_report_finds_fenced_and_bare_json():
    report, obj = skills.split_report(DECODER_OUTPUT)
    assert obj["threat_level"] == 3 and report.startswith("# The Emerald Tablet") and "```" not in report
    report, obj = skills.split_report('Findings first. {"nodes": [{"id": "a"}], "edges": []}')
    assert obj == {"nodes": [{"id": "a"}], "edges": []} and report == "Findings first."
    assert skills.split_report("No JSON here.") == ("No JSON here.", None)


def test_graph_cleaning_clamps_and_reports():
    issues = []
    g = skills.clean_graph(json.loads(skills.FENCE_RE.search(DECODER_OUTPUT).group(1)), issues)
    weights = {n["id"]: n["weight"] for n in g["nodes"]}
    assert weights["as-above"] == 10  # 12 clamped
    assert [e["directionality"] for e in g["edges"]] == ["forward", "both"]  # the edge to a missing node is dropped
    assert any("clamped" in i for i in issues) and any("ghost" in i for i in issues)


def test_memetic_sections_parse_from_headings():
    s = skills.memetic_sections(MEMETIC_OUTPUT)
    assert set(s) == {"original_isolate", "transmission_vectors", "modern_presentation", "inoculation_strategy"}
    assert s["transmission_vectors"].startswith("1908")


def test_file_decoder_analysis_and_see_it_in_the_graph(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/analyses", json={"skill": "esoteric-truth-decoder", "claim_id": "CLM-KYB-001", "text": DECODER_OUTPUT, "produced_by": "claude"})
        assert r.status_code == 201, r.text
        a = r.json()
        assert a["title"] == "The Emerald Tablet" and len(a["payload"]["graph"]["nodes"]) == 3 and a["issues"]
        detail = c.get("/api/claims/CLM-KYB-001").json()
        assert detail["analyses"][0]["id"] == a["id"]
        g = c.get("/api/graph.json").json()
        claim = next(n for n in g["nodes"] if n["id"] == "CLM-KYB-001")
        assert claim["threat_level"] == 3
        assert any(n["kind"] == "symbol" and n["threat_level"] == 8 for n in g["nodes"])
        assert any(e["rel"] == "DECODED_AS" and e["source"] == "CLM-KYB-001" for e in g["edges"])
        assert c.delete(f"/api/analyses/{a['id']}").json() == {"deleted": a["id"]}


def test_graph_matches_its_contract(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((CONTRACTS / "graph.schema.json").read_text(encoding="utf-8"))
    with _client(tmp_path) as c:
        c.post("/api/analyses", json={"skill": "esoteric-truth-decoder", "claim_id": "CLM-KYB-001", "text": DECODER_OUTPUT})
        for url in ("/api/graph.json", "/api/graph.json?sources=true"):
            g = c.get(url).json()
            jsonschema.validate(g, schema)
            ids = {n["id"] for n in g["nodes"]}
            assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
        g = c.get("/api/graph.json").json()
        assert any(n["kind"] == "anomaly" for n in g["nodes"]) and any(e["rel"] == "RIVAL_OF" for e in g["edges"])
        assert all(n["threat_level"] is None for n in g["nodes"] if n["kind"] == "claim" and n["id"] != "CLM-KYB-001")


def test_archaeoastronomy_alignments_are_recomputed_by_the_app(tmp_path):
    payload = {"report": "Shaft alignments at both epochs.", "target": {"name": "Great Pyramid", "lat": 29.9792},
               "orthodox_date": "2560 BC", "alternative_date": "10,500 BCE",
               "alignments": [{"label": "King's south shaft", "star": "Alnitak", "value": 45.0, "side": "south"}]}
    with _client(tmp_path) as c:
        a = c.post("/api/analyses", json={"skill": "archaeoastronomy-verifier", "anomaly_id": "ANOM-PYRAMID-SHAFTS", "payload": payload}).json()
        rows = a["engine_checks"][0]["result"]["rows"]
        at = {y["year_label"]: y for y in rows[0]["at_years"]}
        assert abs(at["2560 BC"]["off_by"]) < 1 and abs(at["10500 BC"]["off_by"]) > 20
        text_only = c.post("/api/analyses", json={"skill": "archaeoastronomy-verifier", "claim_id": "CLM-SPHINX-001", "text": "Prose only."}).json()
        assert text_only["engine_checks"] == [] and any("machine-readable" in i for i in text_only["issues"])


def test_memetic_analysis_and_refusals(tmp_path):
    with _client(tmp_path) as c:
        a = c.post("/api/analyses", json={"skill": "memetic-epidemiologist", "claim_id": "CLM-KYB-001", "text": MEMETIC_OUTPUT}).json()
        assert a["payload"]["inoculation_strategy"].startswith("Read the 1908") and not a["issues"]
        assert c.post("/api/analyses", json={"skill": "esoteric-truth-decoder", "text": "No graph at all."}).status_code == 422
        assert c.post("/api/analyses", json={"skill": "webgl-state-machine-architect", "text": "x"}).status_code == 422
        assert c.post("/api/analyses", json={"skill": "memetic-epidemiologist", "claim_id": "CLM-NOPE", "text": MEMETIC_OUTPUT}).status_code == 422
        assert c.post("/api/analyses", json={"skill": "memetic-epidemiologist"}).status_code == 422


def test_brief_has_what_a_skill_needs(tmp_path):
    with _client(tmp_path) as c:
        b = c.get("/api/claims/CLM-SPHINX-001/brief.json").json()
        assert b["claim"]["stance"] == "alternative" and b["verdict"]["grade"]
        assert b["rival_accounts"][0]["claim_id"] == "CLM-ORTH-SPHINX"
        assert any(a["anomaly_id"] == "ANOM-SPHINX-WEATHERING" for a in b["anomalies"])
        assert all("evidence_type" in e and e["source"]["title"] for e in b["evidence"])
        assert b["file_back"]["path"] == "/api/analyses" and "never changes the verdict" in b["reading_guide"]["verdicts"]
        info = c.get("/api/skills").json()
        assert set(info["skills"]) == {"esoteric-truth-decoder", "archaeoastronomy-verifier", "memetic-epidemiologist", "webgl-state-machine-architect",
                                       "archaeological-intelligence-orchestrator", "geological-weathering-evaluator",
                                       "megalithic-engineering-calculator", "anomalous-archaeometry-analyzer", "universal-symbol-tracer",
                                       "fair-test-planner", "suppression-claim-investigator"}


def test_a_tauri_app_may_read_the_graph_but_not_write(tmp_path):
    with _client(tmp_path) as c:
        r = c.get("/api/graph.json", headers={"Origin": "tauri://localhost"})
        assert r.headers.get("access-control-allow-origin") == "tauri://localhost"
        pre = c.options("/api/analyses", headers={"Origin": "tauri://localhost", "Access-Control-Request-Method": "POST"})
        assert pre.status_code == 400 or "POST" not in pre.headers.get("access-control-allow-methods", "")
        assert "access-control-allow-origin" not in c.get("/api/graph.json", headers={"Origin": "https://evil.example"}).headers
