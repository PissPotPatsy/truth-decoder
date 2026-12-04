"""Adding evidence to a claim: by hand, or from a literature, citation or fact-check candidate."""
import hashlib
import re

from app.grades import EVIDENCE_TYPES, KINDS, LAYERS, STANCES, TYPE_TIER, type_for_tier
from app.models import Chunk, Claim, EvidenceItem, Source
from app.seed import chunk_text


class EvidenceError(ValueError):
    """Input is well-formed but can't be accepted (the message says why)."""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def source_id_for(src: dict) -> str:
    if src.get("doi"):
        return "S-doi-" + slug(src["doi"])
    basis = f"{src.get('title', '')}|{src.get('year', '')}|{src.get('url', '')}".lower()
    return "S-usr-" + hashlib.sha1(basis.encode()).hexdigest()[:10]


def upsert_source(session, src: dict) -> Source:
    if src.get("kind") not in KINDS:
        raise EvidenceError(f"Unknown kind of source '{src.get('kind')}'.")
    if src.get("layer") not in LAYERS:
        raise EvidenceError(f"Side must be one of {', '.join(LAYERS)}.")
    sid = source_id_for(src)
    existing = session.get(Source, sid)
    if existing:
        return existing
    row = Source(source_id=sid, kind=src["kind"], layer=src["layer"], title=src["title"].strip(),
                 authors=[a.strip() for a in src.get("authors") or [] if a and a.strip()], year=src.get("year"),
                 doi=src.get("doi") or None, url=src.get("url") or None, license="metadata_only",
                 needs_verification=not bool(src.get("doi")), external_ids=src.get("external_ids") or {},
                 is_retracted=bool(src.get("is_retracted")), cited_by_count=src.get("cited_by_count"))
    session.add(row)
    session.flush()
    return row


def add_evidence(session, claim_id: str, payload: dict, origin: str = "manual") -> dict:
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise KeyError(f"No claim with id {claim_id}.")
    if payload.get("stance") not in STANCES:
        raise EvidenceError(f"Stance must be one of {', '.join(STANCES)}.")
    if payload.get("source_id"):
        source = session.get(Source, payload["source_id"])
        if source is None:
            raise KeyError(f"No source with id {payload['source_id']}.")
    elif payload.get("source"):
        source = upsert_source(session, payload["source"])
    else:
        raise EvidenceError("Give either source_id or a new source.")

    notes = []
    etype = payload.get("evidence_type")
    if etype is None and payload.get("tier") is not None:
        etype = type_for_tier(payload["tier"])
    if etype is None:
        etype = KINDS.get(source.kind, "argument")
    if etype not in EVIDENCE_TYPES:
        raise EvidenceError(f"Evidence type must be one of {', '.join(EVIDENCE_TYPES)}.")
    tier = TYPE_TIER[etype]
    if source.is_retracted:
        notes.append("This source has been retracted, so it counts as tier 6 and should not carry the verdict.")
        tier = 6

    summary = payload["summary"].strip()
    ev_id = "EV-usr-" + hashlib.sha1(f"{claim_id}|{source.source_id}|{summary}".encode()).hexdigest()[:10]
    if session.get(EvidenceItem, ev_id) is None:
        session.add(EvidenceItem(evidence_id=ev_id, claim_id=claim_id, source_id=source.source_id, stance=payload["stance"],
                                 tier=tier, evidence_type=etype, summary=summary, locator=payload.get("locator") or None,
                                 checks={"retracted": True} if source.is_retracted else {}, origin=origin))
        session.add(Chunk(chunk_id=f"CH-{ev_id}", source_id=source.source_id, evidence_id=ev_id, layer=source.layer,
                          text=chunk_text(source, summary), locator=payload.get("locator") or None))
    session.commit()
    notes.append("Re-run the verdict to weigh the new evidence.")
    return {"evidence_id": ev_id, "source_id": source.source_id, "tier": tier, "evidence_type": etype, "notes": notes}
