"""Level 1: split text into atomic claims and link each to an existing claim when it's the same claim."""
import hashlib
import threading
from datetime import date

from app.embed import cosine, embed_pending
from app.grades import CLAIM_TYPES
from app.llm import make_user
from app.models import Claim
from app.pipeline.prompts import EXTRACT_SYSTEM
from app.pipeline.sameclaim import same_claim

_new_claim = threading.Lock()  # around read-then-insert only, never around a model call


def find_match(text: str, vec, known):
    """(claim it is the same as, nearest claim, that claim's score). The words decide; the embedding only finds the nearest."""
    scored = sorted(((cosine(vec, c.embedding), c) for c in known), key=lambda t: t[0], reverse=True)
    for score, c in scored:
        if same_claim(text, c.text):
            return c, c, score
    return (None, scored[0][1], scored[0][0]) if scored else (None, None, 0.0)


def extract_claims(session, text: str, llm, embedder, settings, originator: str | None = None) -> list[dict]:
    out = llm.json("extract", EXTRACT_SYSTEM, make_user({"text": text}))
    raw = out.get("claims") if isinstance(out.get("claims"), list) else []
    embed_pending(session, embedder)
    known = [c for c in session.query(Claim).all() if c.embedding and c.embed_model == embedder.name]

    results = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        claim_text = str(item.get("text", "")).strip()
        if len(claim_text) < 8:
            continue
        claim_type = item.get("claim_type") if item.get("claim_type") in CLAIM_TYPES else "empirical_world"
        vec = embedder.embed([claim_text])[0]
        match, nearest, score = find_match(claim_text, vec, known)
        if match is not None:
            results.append({"claim_id": match.claim_id, "text": match.text, "claim_type": match.claim_type, "matched": True,
                            "score": round(score, 3), "extracted_text": claim_text, "similar_to": None})
            continue

        claim_id = "CLM-USR-" + hashlib.sha1(claim_text.lower().encode()).hexdigest()[:10]
        with _new_claim:
            claim = session.get(Claim, claim_id)
            if claim is None:
                claim = Claim(claim_id=claim_id, text=claim_text, claim_type=claim_type,
                              originator=item.get("originator") or originator,
                              origin_ref=f"Decoded {date.today().isoformat()}", cluster="Your claims",
                              created_by="user", embedding=vec, embed_model=embedder.name)
                session.add(claim)
                session.commit()  # don't hold the write lock while the next claim is embedded
        known.append(claim)
        near = nearest is not None and score >= settings.match_threshold and nearest.claim_id != claim_id
        results.append({"claim_id": claim_id, "text": claim.text, "claim_type": claim.claim_type, "matched": False,
                        "score": round(score, 3), "extracted_text": claim_text,
                        "similar_to": {"claim_id": nearest.claim_id, "text": nearest.text, "score": round(score, 3)} if near else None})
    return results
