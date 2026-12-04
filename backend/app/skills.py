"""Working alongside agent skills.

The app exposes what a skill needs (a claim brief, the archive graph, the sky engine) and accepts what a skill
produces (an analysis), checking its shape and re-running any alignment it reports with the app's own sky engine.
Analyses are kept as context beside a claim. They never change a verdict; only evidence does."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from app.grades import EVIDENCE_TYPES
from app.models import Analysis, Anomaly, Claim, Edge, EvidenceItem, Site, Source, Verdict

SKILLS = {
    "esoteric-truth-decoder": {
        "title": "Esoteric Truth Decoder",
        "does": "Decodes a tradition's symbols, ciphers and internal logic through four lenses, ending with a node-and-edge graph.",
        "reads": ["GET /api/claims/{id}/brief.json"],
        "files": "An analysis with the report and its graph (nodes with weight and threat_level). The graph appears in the 3D view.",
    },
    "archaeoastronomy-verifier": {
        "title": "Archaeoastronomy verifier",
        "does": "Tests alignments and sky myths at both the orthodox and the alternative date, with live computation.",
        "reads": ["GET /api/claims/{id}/brief.json", "POST /api/sky/compute", "POST /api/sky/when", "POST /api/sky/matches", "POST /api/sky/alignment"],
        "files": "An analysis with the report and any alignments in machine-readable form. The app recomputes each alignment with its own sky engine and shows both.",
    },
    "memetic-epidemiologist": {
        "title": "Memetic epidemiologist",
        "does": "Traces how an esoteric idea travelled and changed from its first form to its modern one.",
        "reads": ["GET /api/claims/{id}/brief.json"],
        "files": "An analysis with the four sections: original isolate, transmission vectors, modern presentation, inoculation strategy.",
    },
    "archaeological-intelligence-orchestrator": {
        "title": "Archaeological intelligence orchestrator",
        "does": "Runs the full seven-phase investigation of a site or artefact (geology, engineering, metrology, sky, symbols, texts) and ends with "
                "a dossier that scores the orthodox and the alternative model side by side.",
        "reads": ["GET /api/sites/{id}/brief.json", "GET /api/search?q=", "GET /api/subject/outside?q=", "POST /api/sky/alignment"],
        "files": "A JSON dossier. The app checks which of the seven phases it covers, redoes each specialist's figures on its section, recomputes "
                 "alignments with its own sky engine, links symbol sites to the atlas, and shows both scorecards.",
        "phase": None, "for": "sites and objects",
    },
    "geological-weathering-evaluator": {
        "title": "Geological weathering evaluator",
        "does": "Weathering, erosion and subsurface data tested against both chronologies: dissolution mass balance, diffusion depths and seismic "
                "P-wave profiles, with paleoclimate windows.",
        "reads": ["GET /api/sites/{id}/brief.json"],
        "files": "The dissolution mass balance, diffusion depths and Vp profiles in JSON. The app redoes the arithmetic with the skill's own "
                 "constants and flags any claimed figure more than 25% off.",
        "phase": 1, "for": "sites",
    },
    "megalithic-engineering-calculator": {
        "title": "Megalithic engineering calculator",
        "does": "Block masses, pulling forces, crews, ground pressure and copper-tool wear for quarrying, moving and raising megaliths.",
        "reads": ["GET /api/sites/{id}/brief.json"],
        "files": "Blocks in JSON (mass or volume and stone, surface, incline, claimed crew and force). The app recomputes force, crew, contact "
                 "pressure and tool wear and flags claimed figures more than 25% off.",
        "phase": 2, "for": "sites",
    },
    "anomalous-archaeometry-analyzer": {
        "title": "Anomalous archaeometry analyzer",
        "does": "Precision metrology, tool marks, alloys, isotopes and dating of anomalous artefacts, with three hypotheses (ancient craft, lost "
                "technology, modern contamination or forgery) scored side by side.",
        "reads": ["GET /api/sites/{id}/brief.json"],
        "files": "Measurements, processes and the hypothesis matrix in JSON. The app checks runout against the freehand threshold, whether the "
                 "instrument was calibrated, process temperatures against documented ancient furnaces, and the matrix.",
        "phase": 3, "for": "objects and sites",
    },
    "universal-symbol-tracer": {
        "title": "Universal symbol tracer",
        "does": "Traces a symbol, glyph or motif across sites, dates and cultures, with the orthodox and the alternative reading in full parity.",
        "reads": ["GET /api/sites/{id}/brief.json", "GET /api/search?q=", "GET /api/sites?q="],
        "files": "A symbol catalogue with dated occurrences in JSON. The app dates every occurrence, finds the earliest and the spread, and links "
                 "each place to its record in the atlas.",
        "phase": 5, "for": "sites, objects and symbols",
    },
    "webgl-state-machine-architect": {
        "title": "WebGL state-machine architect",
        "does": "Turns weighted node-and-edge JSON into a Three.js scene.",
        "reads": ["GET /api/graph.json"],
        "files": "Nothing; it reads the archive graph, which follows docs/contracts/graph.schema.json.",
    },
}
SKILLS["archaeoastronomy-verifier"]["reads"].insert(1, "GET /api/sites/{id}/brief.json")
SKILLS["archaeoastronomy-verifier"]["phase"] = 4
FILING_SKILLS = [k for k in SKILLS if k != "webgl-state-machine-architect"]
SITE_SKILLS = ["archaeological-intelligence-orchestrator", "geological-weathering-evaluator", "megalithic-engineering-calculator",
               "anomalous-archaeometry-analyzer", "archaeoastronomy-verifier", "universal-symbol-tracer"]
DIRECTIONS = {"forward", "backward", "both", "none"}
MAX_NODES, MAX_EDGES = 300, 800


class SkillError(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- parsing pasted output
FENCE_RE = re.compile(r"```(?:json|JSON)?\s*\n(.*?)```", re.S)


def split_report(text: str) -> tuple[str, dict | None]:
    """Separate a skill's prose report from the last JSON object in it (fenced or bare)."""
    text = (text or "").strip()
    for m in reversed(list(FENCE_RE.finditer(text))):
        try:
            obj = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return (text[:m.start()] + text[m.end():]).strip(), obj
    # A bare JSON object at the end of the text.
    end = text.rfind("}")
    while end != -1:
        depth, start = 0, -1
        for i in range(end, -1, -1):
            ch = text[i]
            if ch == "}":
                depth += 1
            elif ch == "{":
                depth -= 1
                if depth == 0:
                    start = i
                    break
        if start == -1:
            break
        try:
            obj = json.loads(text[start:end + 1])
            if isinstance(obj, dict):
                return (text[:start] + text[end + 1:]).strip(), obj
        except json.JSONDecodeError:
            pass
        end = text.rfind("}", 0, start)
    return text, None


SECTION_KEYS = {"original isolate": "original_isolate", "transmission vectors": "transmission_vectors",
                "modern presentation": "modern_presentation", "inoculation strategy": "inoculation_strategy"}


def memetic_sections(text: str) -> dict:
    """Split the epidemiologist's report into its four named sections, by heading."""
    pattern = re.compile(r"^\s*(?:#+\s*|\d+\.\s*)?\**\s*(original isolate|transmission vectors|modern presentation|inoculation strategy)\s*\**\s*:?\**\s*",
                         re.I | re.M)
    hits = list(pattern.finditer(text or ""))
    out = {}
    for i, m in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        out[SECTION_KEYS[m.group(1).lower()]] = text[m.end():end].strip()
    return out


# ---------------------------------------------------------------- validation
def _int_in(v, lo, hi, field, issues, default=None):
    if v is None:
        return default
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        issues.append(f"{field} should be a whole number from {lo} to {hi}; got {v!r}.")
        return default
    if not lo <= n <= hi:
        issues.append(f"{field} {n} is outside {lo} to {hi}; clamped.")
        n = max(lo, min(hi, n))
    return n


def _direction(v) -> str:
    if v is True:
        return "forward"
    if v in (None, False, 0, "0"):
        return "none"
    if isinstance(v, (int, float)):
        return "forward" if v > 0 else "backward"
    s = str(v).strip().lower()
    return s if s in DIRECTIONS else {"bidirectional": "both", "two-way": "both", "out": "forward", "in": "backward",
                                      "directed": "forward", "undirected": "none"}.get(s, "forward")


def clean_graph(graph: dict, issues: list) -> dict:
    nodes_in = graph.get("nodes") or []
    edges_in = graph.get("edges") or graph.get("links") or []
    if not isinstance(nodes_in, list) or not isinstance(edges_in, list):
        raise SkillError("The graph needs 'nodes' and 'edges' lists.")
    if len(nodes_in) > MAX_NODES or len(edges_in) > MAX_EDGES:
        raise SkillError(f"The graph is too large ({len(nodes_in)} nodes, {len(edges_in)} edges); the limit is {MAX_NODES} and {MAX_EDGES}.")
    nodes, seen = [], set()
    for i, n in enumerate(nodes_in):
        if not isinstance(n, dict):
            issues.append(f"Node {i + 1} isn't an object; skipped.")
            continue
        nid = str(n.get("id") or n.get("name") or n.get("label") or "").strip()[:120]
        if not nid or nid in seen:
            issues.append(f"Node {i + 1} has a missing or repeated id; skipped.")
            continue
        seen.add(nid)
        node = {"id": nid, "label": str(n.get("label") or n.get("name") or nid)[:160],
                "group": str(n.get("group") or n.get("type") or n.get("category") or "")[:60] or None,
                "weight": _int_in(n.get("weight"), 1, 10, f"Node '{nid}' weight", issues, 1),
                "threat_level": _int_in(n.get("threat_level"), 0, 10, f"Node '{nid}' threat_level", issues),
                "description": str(n.get("description") or n.get("note") or "")[:600] or None}
        nodes.append(node)
    edges = []
    for i, e in enumerate(edges_in):
        if not isinstance(e, dict):
            issues.append(f"Edge {i + 1} isn't an object; skipped.")
            continue
        src, dst = str(e.get("source") or e.get("from") or ""), str(e.get("target") or e.get("to") or "")
        if src not in seen or dst not in seen:
            issues.append(f"Edge {i + 1} ({src} to {dst}) points at a node that isn't in the graph; skipped.")
            continue
        edges.append({"source": src, "target": dst, "label": str(e.get("label") or e.get("relation") or e.get("type") or "")[:80] or None,
                      "weight": _int_in(e.get("weight"), 1, 10, f"Edge {src} to {dst} weight", issues, 1),
                      "directionality": _direction(e.get("directionality", e.get("directed")))})
    if not nodes:
        raise SkillError("The graph has no usable nodes.")
    return {"nodes": nodes, "edges": edges}


def _alignments(obj: dict) -> list[dict]:
    raw = obj.get("alignments") or obj.get("targets") or []
    return raw if isinstance(raw, list) else []


def _year(v):
    """Accept astronomical years, or strings like '10500 BC', '10,500 BCE', 'AD 2000'."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(BC|BCE)$", s, re.I)
    if m:
        return 1 - float(m.group(1))
    m = re.match(r"^(?:AD|CE)?\s*(-?\d+(?:\.\d+)?)\s*(?:AD|CE)?$", s, re.I)
    return float(m.group(1)) if m else None


def archaeo_checks(obj: dict, issues: list) -> list[dict]:
    """Recompute every machine-readable alignment with the app's own sky engine, at both dates."""
    from app import sky

    target = obj.get("target") or obj.get("site") or {}
    lat = target.get("lat") if isinstance(target, dict) else None
    aligns = _alignments(obj)
    if not aligns:
        return []
    if not isinstance(lat, (int, float)):
        issues.append("Alignments were given without a target latitude, so the app couldn't recompute them.")
        return []
    years = [y for y in (_year(obj.get("orthodox_date")), _year(obj.get("alternative_date"))) if y is not None]
    targets = []
    for a in aligns[:8]:
        if not isinstance(a, dict) or "star" not in a or "value" not in a:
            issues.append("Each alignment needs at least a star and a value in degrees; one was skipped.")
            continue
        q = a.get("quantity", "meridian_altitude")
        if q not in ("meridian_altitude", "rising_azimuth"):
            issues.append(f"Alignment quantity '{q}' isn't one the sky engine checks; skipped.")
            continue
        targets.append({"label": str(a.get("label") or a["star"])[:120], "star": str(a["star"]), "value": float(a["value"]),
                        "quantity": q, "side": a.get("side", "auto") if a.get("side") in ("auto", "north", "south") else "auto"})
    if not targets:
        return []
    spec = {"site": {"name": str(target.get("name", ""))[:120], "lat": float(lat)}, "tolerance": float(obj.get("tolerance", 1.0)),
            "years": years[:4], "targets": targets}
    try:
        return [{"kind": "alignment", "result": sky.alignment_check(spec)}]
    except sky.SkyError as exc:
        issues.append(f"The sky engine couldn't check the alignments: {exc}")
        return []


def _with_site(section, site: dict | None):
    """An alignment section without a latitude takes the position of the site it was filed on."""
    if not isinstance(section, dict) or not site or site.get("lat") is None:
        return section
    target = section.get("target") or section.get("site")
    if isinstance(target, dict) and isinstance(target.get("lat"), (int, float)):
        return section
    base = target if isinstance(target, dict) else {}
    return {**section, "target": {**base, "name": base.get("name") or site.get("name"), "lat": site["lat"]}}


def normalise(skill: str, text: str | None, payload: dict | None, find_site=None, site: dict | None = None) -> tuple[str, dict, list, list]:
    """Return (report, payload, engine_checks, issues) for a skill's output given as raw text, JSON, or both.
    find_site(name, qid) looks a place up in the atlas; site is the record the analysis is filed on, if any."""
    if skill not in FILING_SKILLS:
        raise SkillError(f"Analyses can be filed for {', '.join(FILING_SKILLS)}.")
    issues: list = []
    report, obj = split_report(text or "") if text else ("", None)
    obj = {**(obj or {}), **(payload or {})}
    report = (obj.pop("report", None) or report or "").strip()
    out: dict = {}
    checks: list = []
    if skill == "esoteric-truth-decoder":
        graph = obj.get("graph") if isinstance(obj.get("graph"), dict) else obj if ("nodes" in obj) else None
        if graph is None:
            raise SkillError("The decoder's output needs its JSON graph block (nodes and edges). Paste the whole output, including the JSON.")
        out["graph"] = clean_graph(graph, issues)
        if obj.get("threat_level") is not None:
            out["threat_level"] = _int_in(obj.get("threat_level"), 0, 10, "threat_level", issues)
        for k in ("lenses", "provenance", "ciphers", "symbols"):
            if k in obj:
                out[k] = obj[k]
    elif skill == "archaeoastronomy-verifier":
        obj = _with_site(obj, site)
        for k in ("target", "orthodox_date", "alternative_date", "alignments", "numbers", "tolerance"):
            if k in obj:
                out[k] = obj[k]
        checks = archaeo_checks(obj, issues)
        if not _alignments(obj):
            issues.append("No alignments in machine-readable form. Add an 'alignments' list (star, value, quantity, side) with "
                          "'target' and both dates, and the app will recompute them.")
    elif skill == "memetic-epidemiologist":
        sections = {k: obj[k] for k in SECTION_KEYS.values() if obj.get(k)} or memetic_sections(report)
        missing = [k.replace("_", " ") for k in SECTION_KEYS.values() if k not in sections]
        if missing:
            issues.append(f"Sections not found: {', '.join(missing)}.")
        out.update(sections)
    else:
        from app import skill_checks

        fn = skill_checks.SKILL_CHECKS[skill]
        if not obj:
            issues.append("No JSON block was found, so the app had nothing of its own to recompute; end the output with the skill's JSON.")
        elif skill == "universal-symbol-tracer":
            out, checks = fn(obj, issues, find_site=find_site)
        elif skill == "archaeological-intelligence-orchestrator":
            out, checks = fn(obj, issues, find_site=find_site, sky_check=lambda sec, iss: archaeo_checks(_with_site(sec, site), iss))
        else:
            out, checks = fn(obj, issues)
    if not report and not out:
        raise SkillError("Nothing to file: paste the skill's output.")
    if len(report) > 60000:
        raise SkillError("The report is longer than 60,000 characters.")
    return report, out, checks, issues


def to_dict(a: Analysis) -> dict:
    return {"id": a.id, "skill": a.skill, "skill_title": SKILLS.get(a.skill, {}).get("title", a.skill), "claim_id": a.claim_id,
            "anomaly_id": a.anomaly_id, "site_id": a.site_id, "title": a.title, "report": a.report, "payload": a.payload or {},
            "engine_checks": a.engine_checks or [], "issues": a.issues or [], "produced_by": a.produced_by,
            "created_at": a.created_at.isoformat() if a.created_at else None}


def file_analysis(session, skill: str, *, claim_id=None, anomaly_id=None, site_id=None, title=None, text=None, payload=None,
                  produced_by=None) -> dict:
    from app import sites as gazetteer

    if claim_id and session.get(Claim, claim_id) is None:
        raise SkillError(f"No claim with id {claim_id}.")
    if anomaly_id and session.get(Anomaly, anomaly_id) is None:
        raise SkillError(f"No anomaly with id {anomaly_id}.")
    site = session.get(Site, site_id) if site_id else None
    if site_id and site is None:
        raise SkillError(f"No site or object with id {site_id}.")
    find = lambda name, qid=None: gazetteer.find_site(session, name, qid)  # noqa: E731
    here = {"name": site.name, "lat": site.lat, "lon": site.lon} if site else None
    report, out, checks, issues = normalise(skill, text, payload, find_site=find, site=here)
    if site is None and not (claim_id or anomaly_id) and skill == "archaeological-intelligence-orchestrator":
        named = str(out.get("site_or_artifact_id") or "")
        m = re.search(r"\b(?:SITE|OBJ)-[A-Za-z0-9-]+", named)
        atlas = session.get(Site, m.group(0)) if m else None
        hit = ({"site_id": atlas.site_id, "name": atlas.name} if atlas else find(named, None)) if named else None
        if hit:  # a dossier names what it covers; file it there when the atlas knows that place or object
            site_id = hit["site_id"]
            issues.append(f"Filed on {hit['name']} ({site_id}) in the atlas, the record its site_or_artifact_id names.")
    first_line = next((ln.strip("# *") for ln in report.splitlines() if ln.strip()), "")
    a = Analysis(skill=skill, claim_id=claim_id, anomaly_id=anomaly_id, site_id=site_id, title=(title or first_line or SKILLS[skill]["title"])[:200],
                 report=report, payload=out, engine_checks=checks, issues=issues, produced_by=(produced_by or None) and produced_by[:120],
                 created_at=_now())
    session.add(a)
    session.commit()
    return to_dict(a)


def list_analyses(session, claim_id=None, anomaly_id=None, skill=None, limit=50, site_id=None) -> list[dict]:
    q = session.query(Analysis)
    if site_id:
        q = q.filter_by(site_id=site_id)
    if claim_id:
        q = q.filter_by(claim_id=claim_id)
    if anomaly_id:
        q = q.filter_by(anomaly_id=anomaly_id)
    if skill:
        q = q.filter_by(skill=skill)
    return [to_dict(a) for a in q.order_by(Analysis.id.desc()).limit(max(1, min(limit, 200)))]


# ---------------------------------------------------------------- what skills read
def _latest(session, claim_id):
    return session.query(Verdict).filter_by(claim_id=claim_id).order_by(Verdict.version.desc()).first()


def claim_weight(n_evidence: int) -> int:
    return max(1, min(10, 1 + n_evidence))


def graph_json(session, include_sources: bool = False) -> dict:
    """The archive as weighted nodes and edges, following docs/contracts/graph.schema.json."""
    nodes, edges = [], []
    ev_count: dict = {}
    for (cid,) in session.query(EvidenceItem.claim_id):
        ev_count[cid] = ev_count.get(cid, 0) + 1
    decoder = {}
    for a in session.query(Analysis).filter_by(skill="esoteric-truth-decoder").order_by(Analysis.id):
        if a.claim_id:
            decoder[a.claim_id] = a  # latest wins
    claim_ids = set()
    for c in session.query(Claim).order_by(Claim.claim_id):
        v = _latest(session, c.claim_id)
        an = decoder.get(c.claim_id)
        claim_ids.add(c.claim_id)
        nodes.append({"id": c.claim_id, "label": c.text, "kind": "claim", "group": c.cluster, "stance": c.stance,
                      "weight": claim_weight(ev_count.get(c.claim_id, 0)),
                      "threat_level": (an.payload or {}).get("threat_level") if an else None,
                      "grade": v.grade if v else None, "confidence": v.confidence if v else None,
                      "url": f"#/claim/{c.claim_id}"})
    for e in session.query(Edge):
        if e.src in claim_ids and e.dst in claim_ids and e.rel in ("DEPENDS_ON", "RIVAL_OF"):
            edges.append({"id": f"E{e.id}", "source": e.src, "target": e.dst, "rel": e.rel,
                          "weight": 6 if e.rel == "DEPENDS_ON" else 4,
                          "directionality": "forward" if e.rel == "DEPENDS_ON" else "both"})
    for a in session.query(Anomaly):
        nodes.append({"id": a.anomaly_id, "label": a.title, "kind": "anomaly", "group": a.field, "stance": None,
                      "weight": max(2, min(10, 2 + len(a.source_ids or []))), "threat_level": None, "status": a.status,
                      "grade": None, "confidence": None, "url": f"#/anomalies/{a.anomaly_id}"})
        for cid in a.claim_ids or []:
            if cid in claim_ids:
                edges.append({"id": f"{a.anomaly_id}>{cid}", "source": a.anomaly_id, "target": cid, "rel": "BEARS_ON",
                              "weight": 3, "directionality": "forward"})
    for cid, an in decoder.items():
        g = (an.payload or {}).get("graph") or {}
        prefix = f"A{an.id}:"
        for n in g.get("nodes", []):
            nodes.append({"id": prefix + n["id"], "label": n["label"], "kind": "symbol", "group": n.get("group"), "stance": None,
                          "weight": n.get("weight") or 1, "threat_level": n.get("threat_level"), "grade": None, "confidence": None,
                          "analysis_id": an.id, "description": n.get("description")})
        for i, e in enumerate(g.get("edges", [])):
            edges.append({"id": f"{prefix}e{i}", "source": prefix + e["source"], "target": prefix + e["target"], "rel": e.get("label") or "RELATES_TO",
                          "weight": e.get("weight") or 1, "directionality": e.get("directionality") or "none"})
        if g.get("nodes") and cid in claim_ids:
            hub = prefix + g["nodes"][0]["id"]
            edges.append({"id": f"{prefix}hub", "source": cid, "target": hub, "rel": "DECODED_AS", "weight": 2, "directionality": "forward"})
    if include_sources:
        for s in session.query(Source):
            nodes.append({"id": s.source_id, "label": s.title, "kind": "source", "group": s.layer, "stance": None, "weight": 1,
                          "threat_level": None, "grade": None, "confidence": None})
        for ev in session.query(EvidenceItem):
            edges.append({"id": ev.evidence_id, "source": ev.source_id, "target": ev.claim_id, "rel": ev.stance.upper(),
                          "weight": max(1, 7 - (ev.tier or 6)), "directionality": "forward"})
    return {"version": "1.0", "generated_at": _now().isoformat(), "nodes": nodes, "edges": edges,
            "legend": {"weight": "1 to 10. Claims: 1 plus the number of evidence items, capped at 10. Symbols: as the decoder skill set it.",
                       "threat_level": "0 to 10 from the esoteric-truth-decoder skill, or null when no skill has assessed it.",
                       "directionality": "forward, backward, both or none."}}


def brief(session, detail: dict, anomalies: list[dict]) -> dict:
    """Everything a skill needs to work on one claim, in one document."""
    c, v = detail["claim"], detail.get("latest") or {}
    return {
        "claim": {k: c.get(k) for k in ("claim_id", "text", "claim_type", "originator", "origin_ref", "cluster", "stance", "topic")},
        "verdict": {"grade": v.get("grade"), "confidence": v.get("confidence"), "status": v.get("status"), "judged_by": v.get("judged_by"),
                    "rationale": [r.get("sentence") for r in v.get("rationale") or []], "would_change_if": v.get("would_change_if"),
                    "open_questions": v.get("open_questions") or []},
        "evidence": [{"evidence_id": e["evidence_id"], "stance": e["stance"], "tier": e["tier"], "evidence_type": e.get("evidence_type"),
                      "summary": e["summary"], "source": {"title": e["source_title"], "authors": e.get("authors"), "year": e.get("year"),
                                                          "doi": e.get("doi"), "url": e.get("url"), "layer": e.get("layer"),
                                                          "detail_to_verify": bool(e.get("needs_verification"))}}
                     for e in detail["evidence"]],
        "rival_accounts": detail.get("rivals") or [],
        "anomalies": [{"anomaly_id": a["anomaly_id"], "title": a["title"], "status": a["status"]} for a in anomalies],
        "depends_on": detail.get("dependencies") or [],
        "relied_on_by": detail.get("dependents") or [],
        "provenance": detail.get("provenance") or [],
        "analyses": [{"id": a["id"], "skill": a["skill"], "title": a["title"], "created_at": a["created_at"]} for a in detail.get("analyses") or []],
        "reading_guide": {
            "evidence_types": {k: v for k, v in EVIDENCE_TYPES.items()},
            "tiers": "Tier 1 is replicated data, tier 6 is testimony. Tiers rank the kind of evidence, never who produced it or where it was published.",
            "verdicts": "The verdict follows the evidence on file. An analysis you file is kept beside the claim as context and never changes the verdict; "
                        "to move the verdict, file evidence (POST /api/claims/{id}/evidence) and re-run it.",
        },
        "file_back": {"method": "POST", "path": "/api/analyses",
                      "body": {"skill": "one of " + ", ".join(FILING_SKILLS), "claim_id": c.get("claim_id"),
                               "text": "the skill's full output, including any JSON block", "produced_by": "model or agent name (optional)"}},
    }


# ---------------------------------------------------------------- the research pipeline for a site or object
PHASE_ASKS = {
    1: "Establish the geological baseline: host rock, bedding and joints, the weathering mechanisms, a dissolution mass balance, "
       "diffusion depths and any seismic (Vp) profiles, and the paleoclimate window they imply.",
    2: "Quantify the largest blocks: mass or volume and stone, source quarry and distance, surface and incline, pulling force, crew, "
       "ground pressure, and copper-tool wear and fuel.",
    3: "Measure the precision work and materials: kerfs, drill striations, flatness, runout, alloys, isotopes and dating, with the "
       "instrument and its calibration, and score the three hypotheses.",
    4: "Test the alignments at the mainstream and the alternative dates, with an alignments block (star, value, quantity) the sky engine "
       "can recompute.",
    5: "Trace its symbols, glyphs and motifs across sites and dates, with dated occurrences the app can link to the atlas.",
    6: "Cross-reference the physical findings with ancient texts and traditions (king lists, Berossus, Manetho, Plato, the Popol Vuh, "
       "civilizing-hero myths), noting what post-glacial sea-level rise would have hidden.",
    7: "Run all seven phases and finish with the JSON dossier and the dual-paradigm scorecard.",
}


def pipeline(session, site: Site, base: str = "http://127.0.0.1:8765") -> list[dict]:
    """The seven phases for one site or object: which skill does each, what has been filed, and a request to paste into a chat."""
    from app.skill_checks import PHASES

    filed = session.query(Analysis).filter_by(site_id=site.site_id).order_by(Analysis.id.desc()).all()
    dossiers = [a for a in filed if a.skill == "archaeological-intelligence-orchestrator"]
    out = []
    for ph in PHASES:
        skill = ph["skill"] or "archaeological-intelligence-orchestrator"
        own = [a.id for a in filed if ph["skill"] and a.skill == ph["skill"]]
        in_dossier = [a.id for a in dossiers if ph["n"] in ((a.payload or {}).get("phases_present") or [])]
        hint = None
        if ph["n"] == 4 and site.orientation_count:
            hint = f"{site.orientation_count} published orientation{'s' if site.orientation_count > 1 else ''} on file to start from."
        if ph["n"] == 6 and (site.claim_ids or site.anomaly_ids):
            nc, na = len(site.claim_ids or []), len(site.anomaly_ids or [])
            parts = [f"{n} {w if n == 1 else p}" for n, w, p in ((nc, "claim", "claims"), (na, "anomaly", "anomalies")) if n]
            hint = f"{' and '.join(parts)} in the archive bear{'s' if nc + na == 1 else ''} on it."
        out.append({**ph, "skill": skill, "skill_title": SKILLS[skill]["title"], "analysis_ids": own, "dossier_ids": in_dossier,
                    "status": "filed" if own else "in_dossier" if in_dossier else "open", "hint": hint,
                    "request": request_text(site, skill, ph["n"], base)})
    return out


def request_text(site: Site, skill: str, phase: int | None, base: str) -> str:
    what = "object" if (site.category or "site") == "object" else "site"
    ask = PHASE_ASKS.get(phase or 7, "")
    if skill == "archaeological-intelligence-orchestrator" and phase == 6:
        ask = "Phase 6 only: " + ask
    return (f"Use the {skill} skill on {site.name or site.site_id} (the {what} {site.site_id} in my Truth-Decoder atlas). "
            f"Read its brief at {base}/api/sites/{site.site_id}/brief.json first. {ask} Give the orthodox and the alternative reading equal "
            f"space. End with the skill's JSON block and file the whole output with POST {base}/api/analyses "
            f'{{"skill": "{skill}", "site_id": "{site.site_id}", "text": "<your full output>", "produced_by": "<model>"}}. '
            "If you can't reach the app, I'll paste your output into the site's page.")


def site_brief(session, site: Site, detail: dict, related: dict, base: str = "http://127.0.0.1:8765") -> dict:
    """Everything a skill needs to work on one site or object, in one document."""
    keep = ("site_id", "category", "name", "alt_names", "lat", "lon", "country", "kinds", "kind_labels", "megalithic", "status", "status_text",
            "mainstream_date", "alternative_dates", "mainstream_reading", "alternative_readings", "material", "found_at", "held_at",
            "orientation_list", "periods", "heritage", "external_ids", "notes", "links", "sources")
    return {
        "record": {k: detail.get(k) for k in keep if k in detail},
        "pipeline": [{k: p[k] for k in ("n", "title", "skill", "status", "hint", "request")} for p in pipeline(session, site, base)],
        "analyses": [{"id": a["id"], "skill": a["skill"], "title": a["title"], "created_at": a["created_at"]}
                     for a in list_analyses(session, site_id=site.site_id, limit=50)],
        "archive": related,
        "sky": {"lat": site.lat, "lon": site.lon, "endpoints": ["POST /api/sky/compute", "POST /api/sky/when", "POST /api/sky/matches",
                                                                 "POST /api/sky/alignment", f"GET /api/sites/{site.site_id}/orientation"]}
        if site.lat is not None else None,
        "research": {"search": f"GET {base}/api/search?q=<words>", "outside_sources": f"GET {base}/api/subject/outside?q=<subject>",
                     "atlas": f"GET {base}/api/sites?q=<words>&category=site|object"},
        "reading_guide": {
            "parity": "Present the orthodox and the alternative model with equal care and no dismissive labels; the evidence decides "
                      "which is stronger, and the scorecard should say what would settle it.",
            "dates": "Years are given as 3200 BC or AD 600; the record keeps the mainstream dating and every alternative dating with its basis.",
            "verdicts": "An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence filed on a "
                        "claim does (POST /api/claims/{id}/evidence).",
        },
        "file_back": {"method": "POST", "path": "/api/analyses",
                      "body": {"skill": "one of " + ", ".join(SITE_SKILLS), "site_id": site.site_id,
                               "text": "the skill's full output, including its JSON block", "produced_by": "model or agent name (optional)"},
                      "add_to_record": f"POST /api/sites/{site.site_id}/additions with orientations, alternative_dates or alternative_readings"},
    }
