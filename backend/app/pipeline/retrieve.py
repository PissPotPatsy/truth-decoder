"""Level 3: balanced retrieval from the advocate, counter, primary and neutral layers."""
from app.embed import cosine, embed_pending
from app.models import Chunk, EvidenceItem, Source

LAYERS = ("advocate", "counter", "primary", "neutral")
from app.grades import KINDS, TYPE_TIER  # noqa: E402


def _source_fields(src: Source) -> dict:
    return {"source_id": src.source_id, "source_title": src.title, "year": src.year, "layer": src.layer,
            "needs_verification": src.needs_verification, "url": src.url, "doi": src.doi}


def evidence_dict(ev: EvidenceItem, src: Source) -> dict:
    return {"id": ev.evidence_id, "kind": "evidence", "stance": ev.stance, "tier": ev.tier, "evidence_type": ev.evidence_type,
            "summary": ev.summary, "checks": ev.checks or {}, "origin_claim_id": ev.claim_id,
            **_source_fields(src)}


def retrieve(session, claim, embedder, k_per_layer: int = 3, min_score: float = 0.0) -> list[dict]:
    rows = (session.query(EvidenceItem, Source).join(Source, EvidenceItem.source_id == Source.source_id)
            .filter(EvidenceItem.claim_id == claim.claim_id).order_by(EvidenceItem.tier).all())
    items = [evidence_dict(ev, src) for ev, src in rows]
    own = {i["id"] for i in items}

    embed_pending(session, embedder)
    query = claim.embedding if claim.embed_model == embedder.name and claim.embedding else embedder.embed([claim.text])[0]

    scored = {layer: [] for layer in LAYERS}
    for chunk in session.query(Chunk).all():
        if chunk.evidence_id in own or chunk.layer not in scored:
            continue
        score = cosine(query, chunk.embedding or [])
        if score > min_score:
            scored[chunk.layer].append((score, chunk))

    for layer in LAYERS:
        for score, chunk in sorted(scored[layer], key=lambda t: t[0], reverse=True)[:k_per_layer]:
            src = session.get(Source, chunk.source_id)
            ev = session.get(EvidenceItem, chunk.evidence_id) if chunk.evidence_id else None
            items.append({"id": chunk.chunk_id, "kind": "chunk", "stance": "unassessed",
                          "tier": ev.tier if ev else TYPE_TIER[KINDS.get(src.kind, "argument")], "summary": chunk.text,
                          "score": round(score, 3), "origin_claim_id": ev.claim_id if ev else None,
                          "original_stance": ev.stance if ev else None, "checks": {}, **_source_fields(src)})
    return items
