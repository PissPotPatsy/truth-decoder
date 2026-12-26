"""Adding evidence to a claim: by hand, or from a literature, citation or fact-check candidate."""
import hashlib
import re
import threading

from app.grades import EVIDENCE_TYPES, KINDS, LAYERS, STANCES, TYPE_TIER, type_for_tier
from app.models import Chunk, Claim, EvidenceItem, Source
from app.seed import chunk_text
from app.verify import downgrade_evidence

_filing = threading.Lock()  # two identical requests at once must not both insert


class EvidenceError(ValueError):
    """Input is well-formed but can't be accepted (the message says why)."""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def source_id_for(src: dict) -> str:
    if src.get("doi"):
        return "S-doi-" + slug(src["doi"])
    basis = f"{src.get('title', '')}|{src.get('year', '')}|{src.get('url', '')}".lower()
    return "S-usr-" + hashlib.sha1(basis.encode()).hexdigest()[:10]


def _bare_doi(doi: str | None) -> str:
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", (doi or "").strip().lower())


def upsert_source(session, src: dict) -> Source:
    if src.get("kind") not in KINDS:
        raise EvidenceError(f"Unknown kind of source '{src.get('kind')}'.")
    if src.get("layer") not in LAYERS:
        raise EvidenceError(f"Side must be one of {', '.join(LAYERS)}.")
    doi = _bare_doi(src.get("doi"))
    sid = source_id_for(src | {"doi": doi})
    existing = session.get(Source, sid)
    if existing and doi and _bare_doi(existing.doi) != doi:  # x-1 and x.1 make the same id but are two papers
        sid = f"{sid}-{hashlib.sha1(doi.encode()).hexdigest()[:8]}"
        existing = session.get(Source, sid)
    if existing:
        if src.get("is_retracted") and not existing.is_retracted:
            existing.is_retracted = True
            downgrade_evidence(session, sid)
        return existing
    row = Source(source_id=sid, kind=src["kind"], layer=src["layer"], title=src["title"].strip(),
                 authors=[a.strip() for a in src.get("authors") or [] if a and a.strip()], year=src.get("year"),
                 doi=src.get("doi") or None, url=src.get("url") or None, license="metadata_only",
                 # Flag only what nobody could look up. A missing DOI alone is no mark against a source (ADR-004).
                 needs_verification=not (doi or src.get("url") or src.get("locator")), external_ids=src.get("external_ids") or {},
                 is_retracted=bool(src.get("is_retracted")), cited_by_count=src.get("cited_by_count"))
    session.add(row)
    session.flush()
    return row


def add_evidence(session, claim_id: str, payload: dict, origin: str = "manual") -> dict:
    with _filing:
        return _add_evidence(session, claim_id, payload, origin)


def _add_evidence(session, claim_id: str, payload: dict, origin: str) -> dict:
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
        source = upsert_source(session, payload["source"] | {"locator": payload.get("locator")})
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
    filed = session.get(EvidenceItem, ev_id)
    if filed is not None and filed.stance != payload["stance"]:
        raise EvidenceError(f"This source and summary are already filed on the claim as '{filed.stance}'. Change the summary to file it another way.")
    if filed is None:
        session.add(EvidenceItem(evidence_id=ev_id, claim_id=claim_id, source_id=source.source_id, stance=payload["stance"],
                                 tier=tier, evidence_type=etype, summary=summary, locator=payload.get("locator") or None,
                                 checks={"retracted": True} if source.is_retracted else {}, origin=origin))
        session.add(Chunk(chunk_id=f"CH-{ev_id}", source_id=source.source_id, evidence_id=ev_id, layer=source.layer,
                          text=chunk_text(source, summary), locator=payload.get("locator") or None))
    session.commit()
    notes.append("Re-run the verdict to weigh the new evidence.")
    return {"evidence_id": ev_id, "source_id": source.source_id, "tier": tier, "evidence_type": etype, "notes": notes}
