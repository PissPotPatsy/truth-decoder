"""Level 3: balanced retrieval from the advocate, counter, primary and neutral layers."""
from statistics import median

from app.embed import cosine, embed_pending
from app.models import Chunk, Claim, EvidenceItem, Source

LAYERS = ("advocate", "counter", "primary", "neutral")
from app.grades import KINDS, TYPE_TIER  # noqa: E402

# The lowest similarity that means anything depends on the embedder. Measured over the 36 gold claims, their 94 evidence
# texts and 20 claims about other subjects: nomic-embed-text puts unrelated texts at 0.33 to 0.6, so 0.35 let 99.9% of them
# through. At 0.60 a claim keeps 89% of its own evidence texts and the 20 outside claims find nothing.
MODEL_FLOORS = {"nomic-embed-text": 0.60}
# Embedders nobody has measured here: a text must stand this far above the claim's own median. With nomic-embed-text this
# also gave the outside claims nothing, and kept 74% of a claim's own evidence texts.
UNMEASURED_LEAD, MIN_BACKGROUND = 0.15, 20


def passing(scores: list[float], embedder_name: str, min_score: float):
    """The test a similarity score must pass to count as being about the claim. `min_score` always applies."""
    provider, _, model = embedder_name.partition(":")
    floor = max(min_score, MODEL_FLOORS.get(model.split(":")[0], min_score))
    if provider != "hash" and model.split(":")[0] not in MODEL_FLOORS and len(scores) >= MIN_BACKGROUND:
        floor = max(floor, median(scores) + UNMEASURED_LEAD)
    return lambda score: score > floor


def _source_fields(src: Source) -> dict:
    return {"source_id": src.source_id, "source_title": src.title, "year": src.year, "layer": src.layer,
            "needs_verification": src.needs_verification, "url": src.url, "doi": src.doi}


def evidence_dict(ev: EvidenceItem, src: Source) -> dict:
    return {"id": ev.evidence_id, "kind": "evidence", "stance": ev.stance, "tier": ev.tier, "evidence_type": ev.evidence_type,
            "summary": ev.summary, "checks": ev.checks or {}, "origin_claim_id": ev.claim_id,
            **_source_fields(src)}


def retrieve(session, claim, embedder, k_per_layer: int = 3, min_score: float = 0.0, near_score: float = 0.82) -> list[dict]:
    """The claim's own evidence, everything filed on a claim that says nearly the same (or nearly the opposite), and the
    closest few texts of each layer. What was filed for another claim comes with its stance left open."""
    rows = (session.query(EvidenceItem, Source).join(Source, EvidenceItem.source_id == Source.source_id)
            .filter(EvidenceItem.claim_id == claim.claim_id).order_by(EvidenceItem.tier).all())
    items = [evidence_dict(ev, src) for ev, src in rows]
    own = {i["id"] for i in items}

    embed_pending(session, embedder)
    query = claim.embedding if claim.embed_model == embedder.name and claim.embedding else embedder.embed([claim.text])[0]

    near = [c.claim_id for c in session.query(Claim).filter(Claim.claim_id != claim.claim_id)
            if c.embed_model == embedder.name and cosine(query, c.embedding or []) >= near_score]
    filed_near = {e for (e,) in session.query(EvidenceItem.evidence_id).filter(EvidenceItem.claim_id.in_(near))}

    scored = {layer: [] for layer in LAYERS}
    found = [(cosine(query, chunk.embedding or []), chunk) for chunk in session.query(Chunk).all()]
    about_this = passing([score for score, _ in found], embedder.name, min_score)
    for score, chunk in found:
        if chunk.evidence_id not in own and chunk.layer in scored and (about_this(score) or chunk.evidence_id in filed_near):
            scored[chunk.layer].append((score, chunk))

    for layer in LAYERS:
        ranked = sorted(scored[layer], key=lambda t: t[0], reverse=True)
        chosen = [t for t in ranked if t[1].evidence_id in filed_near]
        chosen += [t for t in ranked if t[1].evidence_id not in filed_near][:k_per_layer]
        for score, chunk in chosen:
            src = session.get(Source, chunk.source_id)
            ev = session.get(EvidenceItem, chunk.evidence_id) if chunk.evidence_id else None
            items.append({"id": chunk.chunk_id, "kind": "chunk", "stance": "unassessed",
                          "tier": ev.tier if ev else TYPE_TIER[KINDS.get(src.kind, "argument")], "summary": chunk.text,
                          "score": round(score, 3), "origin_claim_id": ev.claim_id if ev else None,
                          "original_stance": ev.stance if ev else None, "checks": {}, **_source_fields(src)})
    return items
