"""Working alongside agent skills.

The app exposes what a skill needs (a claim brief, the archive graph, the sky engine) and accepts what a skill
produces (an analysis), checking its shape and re-running any alignment it reports with the app's own sky engine.
Analyses are kept as context beside a claim. They never change a verdict; only evidence does."""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone

from app import skill_checks
from app.grades import EVIDENCE_TYPES
from app.models import Analysis, Anomaly, Claim, Edge, EvidenceItem, Site, Source, Verdict
from app.rivals import shown_grade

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
    "fair-test-planner": {
        "title": "Fair-test planner",
        "does": "Writes a test of a contested claim down before anyone looks at the answer: the pass mark, like-for-like decoys, how many tries, "
                "and a planted target, so a yes can be believed and a no is fair. It also judges published tests, for or against.",
        "reads": ["GET /api/claims/{id}/brief.json", "GET /api/anomalies/{id}", "GET /api/sites/{id}/orientation", "POST /api/sky/alignment"],
        "files": "The plan with its date and hash, and the report. The app keeps the text as it is and redoes none of its figures.",
        "for": "claims, anomalies and sites",
    },
    "suppression-claim-investigator": {
        "title": "Suppression-claim investigator",
        "does": "Takes a claim that an institution hid, destroyed or shut out evidence step by step, and says which steps are on paper. "
                "The accuser and the institution are held to the same rules.",
        "reads": ["GET /api/claims/{id}/brief.json", "GET /api/search?q="],
        "files": "A report with a status and a source for each step, and the first step that isn't documented. The app keeps the text as it is; "
                 "sources go in as evidence.",
        "for": "claims about museums, agencies, churches, journals and companies",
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
TEXT_SKILLS = {"fair-test-planner", "suppression-claim-investigator"}  # their output is prose; any JSON is kept beside it
SITE_SKILLS = ["archaeological-intelligence-orchestrator", "geological-weathering-evaluator", "megalithic-engineering-calculator",
               "anomalous-archaeometry-analyzer", "archaeoastronomy-verifier", "universal-symbol-tracer"]
DIRECTIONS = {"forward", "backward", "both", "none"}
MAX_NODES, MAX_EDGES = 300, 800
MAX_ALIGNMENTS = 8
MAX_NESTING = 60


class SkillError(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- values the database and JSON can hold
def clean_json(v, found: set | None = None, depth: int = 0, numbers: bool = True):
    """A copy that can be stored and sent: NaN and infinity become null, broken characters (lone surrogates) become \ufffd,
    and nesting stops at MAX_NESTING. What was changed is added to found."""
    found = set() if found is None else found
    if isinstance(v, float) and numbers and not math.isfinite(v):
        found.add("number")
        return None
    if isinstance(v, str):
        try:
            v.encode("utf-8")
            return v
        except UnicodeEncodeError:
            found.add("text")
            return re.sub("[\ud800-\udfff]", "\ufffd", v)
    if isinstance(v, (dict, list, tuple)):
        if depth >= MAX_NESTING:
            found.add("nesting")
            return None
        if isinstance(v, dict):
            return {clean_json(str(k), found): clean_json(x, found, depth + 1, numbers) for k, x in v.items()}
        return [clean_json(x, found, depth + 1, numbers) for x in v]
    return v


CLEANED = {"number": "Some figures were NaN or infinity, so they were left blank.",
           "text": "Some characters couldn't be stored, so they were cleaned.",
           "nesting": "Some of the JSON was nested too deeply to keep, so its inner part was left blank."}


# ---------------------------------------------------------------- parsing pasted output
FENCE_RE = re.compile(r"(?:^[ \t>]*```[ \t]*[\w+.-]*|```[ \t]*json\w*)[^\n`]*\n(.*?)```", re.S | re.M | re.I)
_LANG_RE = re.compile(r"```[ \t]*([\w+.-]*)")
_JSON_START = re.compile(r'\{\s*["“„]|\[\s*\{')
_CURLY = str.maketrans("“”„‟", '""""')
_TOKENS = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\]]', re.S)
_TRAILING_COMMA = re.compile(r'("(?:[^"\\]|\\.)*")|,(\s*[}\]])', re.S)
_FILING_KEYS = {"skill", "claim_id", "anomaly_id", "site_id", "title", "text", "produced_by", "payload"}
MAX_BAD_JSON = 40


def _loads(raw: str):
    """(value, repaired); the value is None when the JSON can't be read even with plain quotes and no trailing commas."""
    for text, repaired in ((raw, False), (raw, True), (raw.translate(_CURLY), True)):
        if repaired:
            text = _TRAILING_COMMA.sub(lambda m: m.group(1) or m.group(2), text)
        try:
            return json.loads(text), repaired
        except (ValueError, RecursionError):
            continue
    return None, False


def _balanced(text: str, start: int) -> int | None:
    depth = 0
    for m in _TOKENS.finditer(text, start):
        if m.group(0) in ("{", "["):
            depth += 1
        elif m.group(0) in ("}", "]"):
            depth -= 1
            if depth == 0:
                return m.end()
    return None


def _fenced_json(text: str) -> list[tuple]:
    """(start, end, value or None, repaired) for each fenced block that holds JSON."""
    out = []
    for m in FENCE_RE.finditer(text):
        lang, body = _LANG_RE.search(m.group(0)).group(1).lower(), m.group(1).lstrip()
        if (lang and not lang.startswith("json")) or not _JSON_START.match(body):
            continue
        value, repaired = _loads(m.group(1))
        span = m.span()
        if value is None:
            try:  # a string in the JSON may itself hold a fence
                value, stop = json.JSONDecoder().raw_decode(text, text.index(body[0], m.start(1)))
                span = (m.start(), stop)
            except (ValueError, RecursionError):
                if re.match(r'\{\s*"skill"', body):
                    continue  # a sketch of the filing request, not a result
        out.append((*span, value, repaired))
    return out


def _bare_json(text: str) -> list[tuple]:
    """The same for JSON written straight into the text. Only whole objects count, never a piece of a broken one."""
    out, i, bad, decoder, plain = [], 0, 0, json.JSONDecoder(), text.translate(_CURLY)
    while (m := _JSON_START.search(text, i)) and bad < MAX_BAD_JSON:
        i = m.start()
        try:
            value, stop = decoder.raw_decode(text, i)
            out.append((i, stop, value, False))
        except (ValueError, RecursionError):
            bad += 1
            stop = _balanced(plain, i)
            value, repaired = _loads(text[i:stop]) if stop else (None, False)
            out.append((i, stop or len(text), value, repaired))
            if stop is None:  # cut off: carry on only where a new object starts a line
                stop = text.find("\n{", i) + 1
                if not stop:
                    break
        i = stop
    return out


def _as_result(value, skill: str | None):
    """The skill's JSON object in a parsed value: a filing request gives its payload, a list goes under the key it belongs to."""
    if isinstance(value, dict):
        if "skill" in value and set(value) <= _FILING_KEYS:
            return value["payload"] if isinstance(value.get("payload"), dict) and value["payload"] else None
        return value or None
    if isinstance(value, list):
        for key, fields in skill_checks.LIST_FIELDS.get(skill, ()):
            if any(isinstance(x, dict) and fields & set(skill_checks._keys(x)) for x in value):
                return {key: value}
    return None


def split_report(text: str, issues: list | None = None, skill: str | None = None) -> tuple[str, dict | None]:
    """Separate a skill's prose report from its JSON (fenced or bare). The last object wins; earlier blocks that hold other
    sections of the same skill's output are joined to it. Anything left out or repaired is noted in issues."""
    text, issues = (text or "").strip(), [] if issues is None else issues
    for find in (_fenced_json, _bare_json):
        blocks = find(text)
        usable = [(a, b, obj, rep) for a, b, value, rep in blocks if (obj := _as_result(value, skill))]
        if usable:
            break
    if not usable:
        if any(value is None for _, _, value, _ in blocks):
            issues.append("The JSON in the output couldn't be read, so it wasn't used; check its quotes, commas and brackets.")
        elif any(isinstance(value, list) for _, _, value, _ in blocks):
            issues.append("The JSON in the output is a list, so it wasn't used; put it in an object under the skill's own key.")
        return text, None
    used, obj = [usable[-1]], usable[-1][2]
    sections = skill_checks.SECTION_KEYS.get(skill, set())
    if sections & set(skill_checks._keys(obj)):
        for block in reversed(usable[:-1]):
            keys = set(skill_checks._keys(block[2]))
            if keys & sections and not keys & set(skill_checks._keys(obj)):
                obj = {**block[2], **obj}
                used.insert(0, block)
    if len(used) > 1:
        issues.append(f"The output had {len(used)} JSON blocks with different sections, so the app joined them.")
    if any(rep for *_, rep in used):
        issues.append("The JSON had curly quotes or a trailing comma, which the app repaired.")
    if any(value is None and a > used[-1][0] for a, _, value, _ in blocks):
        issues.append("The last JSON block couldn't be read, so an earlier one was used; check that it's the right one.")
    for a, b, *_ in reversed(used):
        text = text[:a] + text[b:]
    return text.strip(), obj


SECTION_KEYS = {"original isolate": "original_isolate", "transmission vectors": "transmission_vectors",
                "modern presentation": "modern_presentation", "inoculation strategy": "inoculation_strategy"}


_BOLD = r"(?:\*\*|__)?"
_HEADING = re.compile(rf"^(?P<mark>[^\n]{{0,40}}?)(?P<name>{'|'.join(SECTION_KEYS)})\b[ \t]*(?P<end>{_BOLD}[ \t]*:?{_BOLD})[ \t]*(?P<rest>[^\n]?)", re.I | re.M)
_MARK = re.compile(rf"[-*+>]?#*{_BOLD}(?:section|part)?(?:\d+[.):])?{_BOLD}", re.I)  # with its spaces taken out: '-', '##', '1.', '**', 'Section 1:'


def memetic_sections(text: str) -> dict:
    """Split the epidemiologist's report into its four named sections, by heading. A sentence that starts with a section's name
    isn't a heading, a contents list isn't a section, and the first heading of each name counts."""
    text = text or ""
    hits = [m for m in _HEADING.finditer(text) if _MARK.fullmatch(re.sub(r"\s", "", m["mark"]))
            and (re.search(r"[#\d]", m["mark"]) or m["end"] or m["rest"] in ("", "-", "–", "—", "("))]
    names = [SECTION_KEYS[m["name"].lower()] for m in hits]
    adjacent = [not text[a.start("rest"):b.start()].strip() for a, b in zip(hits, hits[1:])]
    listed = {k for i, touching in enumerate(adjacent) if touching for k in (i, i + 1)}
    keep: dict = {}
    for i, name in enumerate(names):
        if name not in keep and not (i in listed and name in names[i + 1:]):
            keep[name] = hits[i]
    order = list(keep.items())
    return {name: text[m.start("rest"):order[i + 1][1].start() if i + 1 < len(order) else len(text)].strip() for i, (name, m) in enumerate(order)}


# ---------------------------------------------------------------- validation
def _int_in(v, lo, hi, field, issues, default=None):
    if v is None:
        return default
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError, OverflowError):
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


def _node_id(*values) -> str:
    """The first value that isn't empty, as an id; 0 is an id like any other."""
    return next((t for t in (str(v).strip()[:120] for v in values if v is not None) if t), "")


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
        nid = _node_id(n.get("id"), n.get("name"), n.get("label"))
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
        src, dst = _node_id(e.get("source"), e.get("from")), _node_id(e.get("target"), e.get("to"))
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
        return 1 - float(m.group(1)) if float(m.group(1)) else None  # there is no year 0 BC
    m = re.match(r"^(?:AD|CE)?\s*(-?\d+(?:\.\d+)?)\s*(?:AD|CE)?$", s, re.I)
    return float(m.group(1)) if m else None


def archaeo_checks(obj: dict, issues: list) -> list[dict]:
    """Recompute every machine-readable alignment with the app's own sky engine, at both dates."""
    from app import sky

    target = obj.get("target") or obj.get("site") or {}
    aligns = _alignments(obj)
    if not aligns:
        return []
    raw_lat = target.get("lat") if isinstance(target, dict) else None
    lat = skill_checks.degrees(raw_lat)
    if raw_lat is None:
        issues.append("Alignments were given without a target latitude, so the app couldn't recompute them.")
        return []
    if lat is None or not -90 <= lat <= 90:
        issues.append(f"The target latitude {skill_checks._shown(raw_lat)} isn't a number of degrees from -90 to 90, so the app couldn't recompute "
                      "the alignments.")
        return []
    years: list = []
    for key in ("orthodox_date", "alternative_date"):
        value = obj.get(key)
        if skill_checks._empty(value):
            continue
        span, why = skill_checks.read_date(value)
        if why:
            issues.append(f"{key} {skill_checks._date_text(value)} {why}{'' if span else ', so the sky was not checked at that date'}.")
        years += [y for y in dict.fromkeys(span or ()) if y not in years]
    if len(aligns) > MAX_ALIGNMENTS:
        issues.append(f"The output has {len(aligns)} alignments; the app checked the first {MAX_ALIGNMENTS}.")
    targets = []
    for a in aligns[:MAX_ALIGNMENTS]:
        if not isinstance(a, dict) or "star" not in a or "value" not in a:
            issues.append("Each alignment needs at least a star and a value in degrees; one was skipped.")
            continue
        q = a.get("quantity", "meridian_altitude")
        if q not in ("meridian_altitude", "rising_azimuth"):
            issues.append(f"Alignment quantity '{q}' isn't one the sky engine checks; skipped.")
            continue
        label, value = str(a.get("label") or a["star"])[:120], skill_checks.degrees(a["value"])
        if value is None:
            given = "nothing given" if skill_checks._empty(a["value"]) else skill_checks._shown(a["value"])
            issues.append(f"Alignment '{label}' has no usable value in degrees ({given}); skipped.")
            continue
        targets.append({"label": label, "star": str(a["star"]), "value": value,
                        "quantity": q, "side": a.get("side", "auto") if a.get("side") in ("auto", "north", "south") else "auto"})
    if not targets:
        return []
    tolerance = 1.0
    if obj.get("tolerance") is not None:
        given = skill_checks.degrees(obj["tolerance"])
        if given is None or given <= 0:
            issues.append(f"The tolerance {skill_checks._shown(obj['tolerance'])} isn't a number of degrees, so the app used 1.")
        else:
            tolerance = given
    spec = {"site": {"name": str(target.get("name", ""))[:120], "lat": lat}, "tolerance": tolerance, "years": years[:4], "targets": targets}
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


def normalise(skill: str, text: str | None, payload: dict | None, find_site=None, site: dict | None = None,
              locate=None) -> tuple[str, dict, list, list]:
    """Return (report, payload, engine_checks, issues) for a skill's output given as raw text, JSON, or both.
    find_site(name, qid) looks a place up in the atlas; site is the record the analysis is filed on, if any;
    locate(name) finds that record from the name a dossier gives."""
    if skill not in FILING_SKILLS:
        raise SkillError(f"Analyses can be filed for {', '.join(FILING_SKILLS)}.")
    issues: list = []
    found: set = set()
    report, obj = split_report(clean_json(text, found), issues, skill) if text else ("", None)
    obj = clean_json({**(obj or {}), **(payload or {})}, found, numbers=False)
    if isinstance(obj.get("report"), str):
        report = obj.pop("report") or report
    elif obj.get("report") is not None:
        issues.append("The JSON's 'report' isn't text, so the text around the JSON was kept as the report.")
    report = report.strip()
    out: dict = {}
    checks: list = []
    if skill == "esoteric-truth-decoder":
        graph = obj.get("graph") if isinstance(obj.get("graph"), dict) else obj if ("nodes" in obj) else None
        if graph is None:
            raise SkillError(" ".join(issues[:1]) + " " * bool(issues) + "The decoder's output needs its JSON graph block (nodes and edges). Paste the whole output, including the JSON.")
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
    elif skill in TEXT_SKILLS:
        out.update(obj)
    else:
        fn = skill_checks.SKILL_CHECKS[skill]
        if not obj and any("JSON in the output" in i for i in issues):
            pass  # already explained: there is JSON, but it couldn't be used
        elif not obj:
            issues.append("No JSON block was found, so the app had nothing of its own to recompute; end the output with the skill's JSON.")
        elif skill == "universal-symbol-tracer":
            out, checks = fn(obj, issues, find_site=find_site)
        elif skill == "archaeological-intelligence-orchestrator":
            site = site or (locate(skill_checks.dossier_name(obj)) if locate else None)
            out, checks = fn(obj, issues, find_site=find_site, sky_check=lambda sec, iss: archaeo_checks(_with_site(sec, site), iss))
        else:
            out, checks = fn(obj, issues)
    if not report and not out:
        raise SkillError("Nothing to file: paste the skill's output.")
    if len(report) > 60000:
        raise SkillError("The report is longer than 60,000 characters.")
    out, checks = clean_json(out, found), clean_json(checks, found)
    return report, out, checks, clean_json(issues) + [CLEANED[k] for k in CLEANED if k in found]


def to_dict(a: Analysis) -> dict:
    return {"id": a.id, "skill": a.skill, "skill_title": SKILLS.get(a.skill, {}).get("title", a.skill), "claim_id": a.claim_id,
            "anomaly_id": a.anomaly_id, "site_id": a.site_id, "title": a.title, "report": a.report, "payload": clean_json(a.payload or {}),
            "engine_checks": clean_json(a.engine_checks or []), "issues": clean_json(a.issues or []), "produced_by": a.produced_by,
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
    hit = None

    def locate(named):  # a dossier names what it covers; file it there when the atlas knows that place or object
        nonlocal hit
        m = re.search(r"\b(?:SITE|OBJ)-[A-Za-z0-9-]+", named or "")
        atlas = session.get(Site, m.group(0)) if m else None
        hit = ({"site_id": atlas.site_id, "name": atlas.name, "lat": atlas.lat, "lon": atlas.lon} if atlas else find(named, None)) if named else None
        return hit

    report, out, checks, issues = normalise(skill, text, payload, find_site=find, site=here,
                                            locate=None if site or claim_id or anomaly_id else locate)
    if hit:
        site_id = hit["site_id"]
        issues.append(f"Filed on {hit['name']} ({site_id}) in the atlas, the record its site_or_artifact_id names.")
    first_line = next((ln.strip("# *") for ln in report.splitlines() if ln.strip()), "")
    a = Analysis(skill=skill, claim_id=claim_id, anomaly_id=anomaly_id, site_id=site_id, title=clean_json(title or first_line or SKILLS[skill]["title"])[:200],
                 report=report, payload=out, engine_checks=checks, issues=issues, produced_by=(produced_by or None) and clean_json(produced_by[:120]),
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
    decoded = {cid: clean_json(a.payload or {}) for cid, a in decoder.items()}
    claim_ids = set()
    for c in session.query(Claim).order_by(Claim.claim_id):
        grade, confidence = shown_grade(_latest(session, c.claim_id))
        claim_ids.add(c.claim_id)
        nodes.append({"id": c.claim_id, "label": c.text, "kind": "claim", "group": c.cluster, "stance": c.stance,
                      "weight": claim_weight(ev_count.get(c.claim_id, 0)),
                      "threat_level": decoded.get(c.claim_id, {}).get("threat_level"),
                      "grade": grade, "confidence": confidence,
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
        g = decoded[cid].get("graph") or {}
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
