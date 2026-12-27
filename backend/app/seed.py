"""Load the hand-graded gold set into the database."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from app.grades import GRADE_NAMES
from app.models import Anomaly, Chunk, Claim, Edge, EvidenceItem, GoldSnapshot, LexiconEntry, Source, Verdict

# What databases from before snapshots were seeded with; never edit this file, corrections go in gold_set.json.
BASELINE_PATH = Path(__file__).resolve().parents[1] / "seed" / "gold_set_first_release.json"
CITE_RE = re.compile(r"\s*\[(EV-[^\]]+)\]")
SOURCE_FIELDS = ("kind", "layer", "title", "authors", "year", "doi", "url", "license",
                 "provenance_status", "provenance_note", "provenance_evidence", "needs_verification",
                 "is_retracted", "external_ids", "cited_by_count")
CHECKED_FIELDS = ("needs_verification", "is_retracted", "external_ids", "cited_by_count")  # the source check writes these too
# What a correction to a shipped row may change. Identity and bookkeeping columns stay out.
SYNCED = {Source: tuple(f for f in SOURCE_FIELDS if f not in CHECKED_FIELDS),
          Claim: ("text", "claim_type", "originator", "origin_ref", "cluster", "stance", "topic"),
          EvidenceItem: ("claim_id", "source_id", "stance", "summary", "quote", "locator", "evidence_type", "tier", "checks"),
          Edge: ("weight", "note"),
          LexiconEntry: ("modern", "is_real_science", "fit", "edge_type", "overstatement_risk", "note"),
          Anomaly: ("title", "field", "observation", "why_it_matters", "status", "status_note", "standard_explanations",
                    "alternative_explanations", "would_settle", "claim_ids", "source_ids", "checks")}


def load_gold(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def rationale_to_items(text: str) -> list[dict]:
    items = []
    for sentence in re.split(r"(?<=[.!?\]])\s+(?=[A-Z])", text.strip()):
        cites = CITE_RE.findall(sentence)
        clean = CITE_RE.sub("", sentence).strip()
        if clean:
            items.append({"sentence": clean, "cites": cites})
    return items


def chunk_text(source: Source, summary: str) -> str:
    year = f" ({source.year})" if source.year and source.year > 0 else ""
    return f"{source.title}{year}: {summary}"


def _source(s: dict) -> Source:
    return Source(source_id=s["source_id"], **{k: s[k] for k in SOURCE_FIELDS if k in s})


def _claim(c: dict) -> Claim:
    return Claim(claim_id=c["claim_id"], text=c["text"], claim_type=c["claim_type"],
                 originator=c.get("originator"), origin_ref=c.get("origin_ref"),
                 cluster=c.get("cluster", "Unsorted"), created_by="gold",
                 stance=c.get("stance", "unclassified"), topic=c.get("topic"))


def _evidence(e: dict, src: Source) -> tuple[EvidenceItem, Chunk]:
    ev = EvidenceItem(evidence_id=e["evidence_id"], claim_id=e["claim_id"], source_id=e["source_id"],
                      stance=e["stance"], tier=e["tier"], evidence_type=e.get("evidence_type"), summary=e["summary"],
                      quote=e.get("quote"), locator=e.get("locator"), checks=e.get("checks", {}), origin="gold")
    ch = Chunk(chunk_id=f"CH-{e['evidence_id']}", source_id=src.source_id, evidence_id=e["evidence_id"],
               layer=src.layer, text=chunk_text(src, e["summary"]), locator=e.get("locator"))
    return ev, ch


def change_note(c: dict) -> str:
    """One re-grading by hand, in words: when, from what to what, and why."""
    day, old, new = datetime.fromisoformat(c["at"]), c["from"], c["to"]
    names = [GRADE_NAMES[x["grade"]] for x in (old, new)]
    if old["grade"] == new["grade"]:
        what = f"confidence changed from {old['confidence']:.2f} to {new['confidence']:.2f}; the grade stays {names[0]}."
    else:
        what = f"changed from {names[0]} (confidence {old['confidence']:.2f}) to {names[1]} (confidence {new['confidence']:.2f})."
    return f"{day.day} {day:%B %Y}: {what} {c['why']}"


def _gold_verdict(c: dict, filed: dict | None = None) -> Verdict:
    """`filed` maps shipped evidence that was left out to the owner's item from the same paper, so citations still lead somewhere."""
    g, filed = c["gold"], filed or {}
    items = [i | {"cites": list(dict.fromkeys(filed.get(x, x) for x in i["cites"]))} for i in rationale_to_items(g["rationale"])]
    return Verdict(claim_id=c["claim_id"], version=0, status="graded", grade=g["grade"],
                   confidence=g["confidence"], rationale=items,
                   would_change_if=g.get("would_change_if", ""), open_questions=g.get("open_questions", []),
                   cited_evidence=sorted({cid for i in items for cid in i["cites"]}),
                   notes=[change_note(x) for x in g.get("changes", [])],
                   judged_at=datetime.fromisoformat(g["changes"][-1]["at"]).replace(tzinfo=timezone.utc) if g.get("changes") else datetime.now(timezone.utc),
                   judged_by="gold:hand-graded")


def _anomaly(a: dict) -> Anomaly:
    fields = {k: v for k, v in a.items() if k != "anomaly_id"}
    return Anomaly(anomaly_id=a["anomaly_id"], created_by="gold", **fields,
                   history=[{"at": "2026-10-08", "status": a.get("status", "open"), "note": "Entered by hand from the evidence on file."}])


def _edge(e: dict) -> Edge:
    return Edge(src=e["src"], dst=e["dst"], rel=e["rel"], weight=e.get("weight"), note=e.get("note", ""))


def _save_snapshot(session, data: dict) -> None:
    row = session.get(GoldSnapshot, 1)
    if row is None:
        session.add(GoldSnapshot(id=1, data=data))
    elif row.data != data:
        row.data, row.taken_at = data, datetime.now(timezone.utc)


def seed(session, data: dict, embedder=None, force: bool = False) -> dict:
    if session.query(Source).count() and not force:
        return {"skipped": True, "synced": sync_gold(session, data)}
    if force:
        for model in (Verdict, Chunk, EvidenceItem, Edge, LexiconEntry, Anomaly, Claim, Source):
            session.query(model).delete()

    sources = {}
    for s in data["sources"]:
        src = _source(s)
        sources[src.source_id] = src
        session.add(src)
    for c in data["claims"]:
        session.add(_claim(c))
    session.flush()
    for e in data["evidence"]:
        for row in _evidence(e, sources[e["source_id"]]):
            session.add(row)
    for e in data.get("edges", []):
        session.add(_edge(e))
    for lx in data.get("lexicon", []):
        session.add(LexiconEntry(**lx))
    for c in data["claims"]:
        session.add(_gold_verdict(c))
    for a in data.get("anomalies", []):
        session.add(_anomaly(a))
    _save_snapshot(session, data)
    session.commit()

    embedded = 0
    if embedder is not None:
        from app.embed import embed_pending

        embedded = embed_pending(session, embedder)
    return {"sources": len(data["sources"]), "claims": len(data["claims"]), "evidence": len(data["evidence"]),
            "anomalies": len(data.get("anomalies", [])), "embedded": embedded}


def _values(row, names) -> dict:
    """A row's values, with the column default where a freshly built one was given none."""
    out = {}
    for n in names:
        v, col = getattr(row, n), type(row).__table__.columns[n]
        if v is None and col.default is not None:
            v = col.default.arg(None) if col.default.is_callable else col.default.arg
        out[n] = v
    return out


def _correct(row, old, new, names, owned: bool = False) -> str:
    """Bring one shipped row up to date, unless its owner changed it. `old` is the row as it was last shipped.
    Returns "corrected", "kept" (a correction the owner's own version was kept over) or "same"."""
    now, want = {n: getattr(row, n) for n in names}, _values(new, names)
    had = _values(old, names) if old is not None else None
    owned = owned or had is None or any(now[n] is not None and now[n] != had[n] for n in names)
    behind = [n for n in names if now[n] != want[n]]
    if owned:
        return "kept" if behind and had != want else "same"
    for n in behind:
        setattr(row, n, want[n])
    return "corrected" if behind else "same"


def _owner_set_status(a: Anomaly) -> bool:
    """True when a person changed this shipped anomaly's status, even if it is back where it started."""
    h = a.history or []
    return any(x.get("by") != "gold" and x.get("status") != prev.get("status") for prev, x in zip(h, h[1:]))


def _correct_source(row: Source, old: Source | None, new: Source) -> str:
    before = (row.title, row.year, row.doi)
    result = _correct(row, old, new, SYNCED[Source])
    if old is None or result == "kept" or any(getattr(row, n) != v for n, v in _values(new, SYNCED[Source]).items()):
        return result
    had, want = _values(old, CHECKED_FIELDS), _values(new, CHECKED_FIELDS)
    fresh = (row.title, row.year, row.doi) != before
    if fresh:  # what the source check found was about the old citation
        row.verified_at = row.verify_note = None
    for n in CHECKED_FIELDS:
        value = getattr(row, n)
        if value != want[n] and (fresh or value is None or value == had[n]):
            setattr(row, n, want[n])
            result = "corrected"
    return result


def _already_filed(session, data: dict) -> dict:
    """Shipped evidence that isn't on file but whose paper (by DOI) the owner filed on the same claim, with the owner's item."""
    from app.evidence import _bare_doi

    dois = {s["source_id"]: _bare_doi(s.get("doi")) for s in data["sources"]}
    theirs = {}
    for ev, src in (session.query(EvidenceItem, Source).join(Source, EvidenceItem.source_id == Source.source_id)
                    .filter(EvidenceItem.origin.isnot(None), EvidenceItem.origin != "gold").order_by(EvidenceItem.evidence_id)):
        if src.doi and src.source_id not in dois:
            theirs.setdefault((ev.claim_id, _bare_doi(src.doi)), ev.evidence_id)
    if not theirs:
        return {}
    on_file = {i for (i,) in session.query(EvidenceItem.evidence_id)}
    return {e["evidence_id"]: theirs[e["claim_id"], dois[e["source_id"]]] for e in data["evidence"]
            if e["evidence_id"] not in on_file and (e["claim_id"], dois[e["source_id"]]) in theirs}


def sync_gold(session, data: dict) -> dict:
    """Bring an existing database up to date with a newer gold set, without touching your own work.
    Adds gold rows that are missing, fills in stance, topic and evidence type where an older version left them empty,
    and updates the hand-graded version 0 verdicts. A shipped row that still reads as it was last shipped takes the
    correction; one you changed keeps your version. A paper you filed on a claim before it was shipped isn't added again. Model verdicts, your evidence and your anomalies are left alone."""
    out = {"sources": 0, "claims": 0, "evidence": 0, "edges": 0, "anomalies": 0, "lexicon": 0, "regraded": 0, "updated": 0,
           "corrected": 0, "kept": 0}
    snapshot = session.get(GoldSnapshot, 1)
    shipped = snapshot.data if snapshot else load_gold(BASELINE_PATH)
    was = {kind: {x[key]: x for x in shipped.get(kind, [])} for kind, key in
           (("sources", "source_id"), ("claims", "claim_id"), ("evidence", "evidence_id"), ("anomalies", "anomaly_id"), ("lexicon", "esoteric"))}

    def count(result):
        if result != "same":
            out[result] += 1
        return result == "corrected"

    filed = _already_filed(session, data)
    spare = {e["source_id"] for e in data["evidence"] if e["evidence_id"] in filed} \
        - {e["source_id"] for e in data["evidence"] if e["evidence_id"] not in filed} \
        - {i for a in data.get("anomalies", []) for i in a.get("source_ids") or []} - {e["dst"] for e in data.get("edges", [])}
    sources, stale_sources, stale_evidence = {s.source_id: s for s in session.query(Source)}, set(), set()
    for s in data["sources"]:
        row, old = sources.get(s["source_id"]), was["sources"].get(s["source_id"])
        if row is None and s["source_id"] in spare:
            continue
        if row is None:
            src = _source(s)
            session.add(src)
            sources[src.source_id] = src
            out["sources"] += 1
        elif count(_correct_source(row, _source(old) if old else None, _source(s))):
            stale_sources.add(row.source_id)
    for c in data["claims"]:
        row, old = session.get(Claim, c["claim_id"]), was["claims"].get(c["claim_id"])
        if row is None:
            session.add(_claim(c))
            out["claims"] += 1
        elif row.created_by == "gold":
            before, first = (row.stance, row.topic), old or c
            if row.stance in (None, "unclassified") and first.get("stance"):
                row.stance = first["stance"]
            if row.topic is None and first.get("topic"):
                row.topic = first["topic"]
            out["updated"] += (row.stance, row.topic) != before
            text = row.text
            count(_correct(row, _claim(old) if old else None, _claim(c), SYNCED[Claim]))
            if row.text != text:
                row.embedding = row.embed_model = None
    session.flush()
    for e in data["evidence"]:
        row, old = session.get(EvidenceItem, e["evidence_id"]), was["evidence"].get(e["evidence_id"])
        if e["evidence_id"] in filed:
            out["kept"] += old is None
        elif row is None:
            ev, ch = _evidence(e, sources[e["source_id"]])
            session.add(ev)
            if session.get(Chunk, ch.chunk_id) is None:
                session.add(ch)
            out["evidence"] += 1
        elif row.origin in (None, "gold"):
            # Tier 6 because the source check found a retraction, not because anyone edited it.
            found = bool((row.checks or {}).get("retracted")) and not ((old or e).get("checks") or {}).get("retracted") \
                and bool(sources[row.source_id].is_retracted)
            if row.evidence_type is None and (old or e).get("evidence_type"):
                row.evidence_type = (old or e)["evidence_type"]
                row.tier = row.tier if found else (old or e)["tier"]
                out["updated"] += 1
            names = [n for n in SYNCED[EvidenceItem] if not (found and n in ("tier", "checks"))]
            if count(_correct(row, _evidence(old, sources[e["source_id"]])[0] if old else None,
                              _evidence(e, sources[e["source_id"]])[0], names)):
                stale_evidence.add(row.evidence_id)
    if stale_sources or stale_evidence:
        session.flush()
        for ch, ev in session.query(Chunk, EvidenceItem).join(EvidenceItem, Chunk.evidence_id == EvidenceItem.evidence_id):
            if ev.evidence_id in stale_evidence or ev.source_id in stale_sources:
                src = sources[ev.source_id]
                ch.source_id, ch.layer, ch.locator = src.source_id, src.layer, ev.locator
                text = chunk_text(src, ev.summary)
                if ch.text != text:
                    ch.text, ch.embedding, ch.embed_model = text, None, None
    links = {(x.src, x.dst, x.rel): x for x in session.query(Edge)}
    old_links = {(e["src"], e["dst"], e["rel"]): e for e in shipped.get("edges", [])}
    for e in data.get("edges", []):
        key = (e["src"], e["dst"], e["rel"])
        if key not in links:
            session.add(_edge(e))
            out["edges"] += 1
        else:
            count(_correct(links[key], _edge(old_links[key]) if key in old_links else None, _edge(e), SYNCED[Edge]))
    words = {x.esoteric: x for x in session.query(LexiconEntry)}
    for lx in data.get("lexicon", []):
        row, old = words.get(lx["esoteric"]), was["lexicon"].get(lx["esoteric"])
        if row is None:
            session.add(LexiconEntry(**lx))
            out["lexicon"] += 1
        else:
            count(_correct(row, LexiconEntry(**old) if old else None, LexiconEntry(**lx), SYNCED[LexiconEntry]))
    for c in data["claims"]:
        v0 = session.query(Verdict).filter_by(claim_id=c["claim_id"], version=0).first()
        fresh = _gold_verdict(c, filed)
        graded = ("grade", "confidence", "rationale", "would_change_if", "open_questions", "cited_evidence", "notes")
        if v0 is None:
            session.add(fresh)
        elif (v0.judged_by or "").startswith("gold") and any(getattr(v0, k) != getattr(fresh, k) for k in graded):
            if fresh.notes != v0.notes:
                v0.judged_at = fresh.judged_at
            for k in graded:
                setattr(v0, k, getattr(fresh, k))
            out["regraded"] += 1
    for a in data.get("anomalies", []):
        row, old = session.get(Anomaly, a["anomaly_id"]), was["anomalies"].get(a["anomaly_id"])
        if row is None:
            session.add(_anomaly(a))
            out["anomalies"] += 1
        elif row.created_by == "gold" and count(_correct(row, _anomaly(old) if old else None, _anomaly(a), SYNCED[Anomaly],
                                                         owned=_owner_set_status(row))):
            row.updated_at = datetime.now(timezone.utc)
            row.history = [*(row.history or []), {"at": row.updated_at.isoformat(), "status": row.status, "by": "gold",
                                                  "note": "Corrected in an update to the app's own research."}]
    _save_snapshot(session, data)
    session.commit()
    return out
