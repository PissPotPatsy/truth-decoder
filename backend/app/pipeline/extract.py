"""Level 1: split text into atomic claims and link each to an existing claim when it's the same claim."""
import hashlib
from datetime import date

from app.embed import cosine, embed_pending
from app.grades import CLAIM_TYPES
from app.llm import make_user
from app.models import Claim
from app.pipeline.prompts import EXTRACT_SYSTEM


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
        best, best_score = None, 0.0
        for c in known:
            score = cosine(vec, c.embedding)
            if score > best_score:
                best, best_score = c, score

        if best is not None and best_score >= settings.match_threshold:
            results.append({"claim_id": best.claim_id, "text": best.text, "claim_type": best.claim_type,
                            "matched": True, "score": round(best_score, 3), "extracted_text": claim_text})
            continue

        claim_id = "CLM-USR-" + hashlib.sha1(claim_text.lower().encode()).hexdigest()[:10]
        claim = session.get(Claim, claim_id)
        if claim is None:
            claim = Claim(claim_id=claim_id, text=claim_text, claim_type=claim_type,
                          originator=item.get("originator") or originator,
                          origin_ref=f"Decoded {date.today().isoformat()}", cluster="Your claims",
                          created_by="user", embedding=vec, embed_model=embedder.name)
            session.add(claim)
            known.append(claim)
        results.append({"claim_id": claim_id, "text": claim.text, "claim_type": claim.claim_type,
                        "matched": False, "score": round(best_score, 3), "extracted_text": claim_text})
    session.commit()
    return results
