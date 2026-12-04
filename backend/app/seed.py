"""Load the hand-graded gold set into the database."""
import json
import re
from pathlib import Path

from app.models import Anomaly, Chunk, Claim, Edge, EvidenceItem, LexiconEntry, Source, Verdict

CITE_RE = re.compile(r"\s*\[(EV-[^\]]+)\]")
SOURCE_FIELDS = ("kind", "layer", "title", "authors", "year", "doi", "url", "license",
                 "provenance_status", "provenance_note", "provenance_evidence", "needs_verification",
                 "is_retracted", "external_ids", "cited_by_count")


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


def _gold_verdict(c: dict) -> Verdict:
    g = c["gold"]
    items = rationale_to_items(g["rationale"])
    return Verdict(claim_id=c["claim_id"], version=0, status="graded", grade=g["grade"],
                   confidence=g["confidence"], rationale=items,
                   would_change_if=g.get("would_change_if", ""), open_questions=g.get("open_questions", []),
                   cited_evidence=sorted({cid for i in items for cid in i["cites"]}),
                   judged_by="gold:hand-graded")


def _anomaly(a: dict) -> Anomaly:
    fields = {k: v for k, v in a.items() if k != "anomaly_id"}
    return Anomaly(anomaly_id=a["anomaly_id"], created_by="gold", **fields,
                   history=[{"at": "2026-10-08", "status": a.get("status", "open"), "note": "Hand-entered in the gold set."}])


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
        session.add(Edge(src=e["src"], dst=e["dst"], rel=e["rel"], weight=e.get("weight"), note=e.get("note", "")))
    for lx in data.get("lexicon", []):
        session.add(LexiconEntry(**lx))
    for c in data["claims"]:
        session.add(_gold_verdict(c))
    for a in data.get("anomalies", []):
        session.add(_anomaly(a))
    session.commit()

    embedded = 0
    if embedder is not None:
        from app.embed import embed_pending

        embedded = embed_pending(session, embedder)
    return {"sources": len(data["sources"]), "claims": len(data["claims"]), "evidence": len(data["evidence"]),
            "anomalies": len(data.get("anomalies", [])), "embedded": embedded}


def sync_gold(session, data: dict) -> dict:
    """Bring an existing database up to date with a newer gold set, without touching your own work.
    Adds gold sources, claims, evidence, links and anomalies that are missing; fills in stance, topic and evidence
    type where an older version left them empty; and updates the hand-graded version 0 verdicts when the gold set
    re-grades them. Model verdicts, your evidence and your anomalies are left alone."""
    out = {"sources": 0, "claims": 0, "evidence": 0, "edges": 0, "anomalies": 0, "regraded": 0, "updated": 0}
    sources = {s.source_id: s for s in session.query(Source)}
    for s in data["sources"]:
        if s["source_id"] not in sources:
            src = _source(s)
            session.add(src)
            sources[src.source_id] = src
            out["sources"] += 1
    for c in data["claims"]:
        row = session.get(Claim, c["claim_id"])
        if row is None:
            session.add(_claim(c))
            out["claims"] += 1
        elif row.created_by == "gold":
            before = (row.stance, row.topic)
            if row.stance in (None, "unclassified") and c.get("stance"):
                row.stance = c["stance"]
            if row.topic is None and c.get("topic"):
                row.topic = c["topic"]
            out["updated"] += (row.stance, row.topic) != before
    session.flush()
    for e in data["evidence"]:
        row = session.get(EvidenceItem, e["evidence_id"])
        if row is None:
            ev, ch = _evidence(e, sources[e["source_id"]])
            session.add(ev)
            if session.get(Chunk, ch.chunk_id) is None:
                session.add(ch)
            out["evidence"] += 1
        elif row.evidence_type is None and e.get("evidence_type"):
            row.evidence_type, row.tier = e["evidence_type"], e["tier"]
            out["updated"] += 1
    have = {(x.src, x.dst, x.rel) for x in session.query(Edge)}
    for e in data.get("edges", []):
        if (e["src"], e["dst"], e["rel"]) not in have:
            session.add(Edge(src=e["src"], dst=e["dst"], rel=e["rel"], weight=e.get("weight"), note=e.get("note", "")))
            out["edges"] += 1
    for c in data["claims"]:
        v0 = session.query(Verdict).filter_by(claim_id=c["claim_id"], version=0).first()
        fresh = _gold_verdict(c)
        if v0 is None:
            session.add(fresh)
        elif (v0.judged_by or "").startswith("gold") and (v0.grade, v0.confidence, v0.rationale) != (fresh.grade, fresh.confidence, fresh.rationale):
            for k in ("grade", "confidence", "rationale", "would_change_if", "open_questions", "cited_evidence"):
                setattr(v0, k, getattr(fresh, k))
            out["regraded"] += 1
    for a in data.get("anomalies", []):
        if session.get(Anomaly, a["anomaly_id"]) is None:
            session.add(_anomaly(a))
            out["anomalies"] += 1
    session.commit()
    return out
