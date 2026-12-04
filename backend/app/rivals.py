"""Rival accounts: an alternative claim and the orthodox claim that answers the same question."""
from app.models import Claim, Edge, Verdict


def latest_verdict(session, claim_id):
    return session.query(Verdict).filter_by(claim_id=claim_id).order_by(Verdict.version.desc()).first()


def rival_ids(session, claim_id: str) -> list[str]:
    ids = [e.dst for e in session.query(Edge).filter_by(src=claim_id, rel="RIVAL_OF")]
    ids += [e.src for e in session.query(Edge).filter_by(dst=claim_id, rel="RIVAL_OF")]
    return list(dict.fromkeys(ids))


def claim_card(session, claim_id: str) -> dict | None:
    c = session.get(Claim, claim_id)
    if c is None:
        return None
    v = latest_verdict(session, claim_id)
    return {"claim_id": c.claim_id, "text": c.text, "stance": c.stance, "topic": c.topic, "cluster": c.cluster,
            "grade": v.grade if v else None, "confidence": v.confidence if v else None,
            "needs_review": bool(v.needs_review) if v else False}


def rivals(session, claim_id: str) -> list[dict]:
    return [r for r in (claim_card(session, i) for i in rival_ids(session, claim_id)) if r]


def head_to_head(session) -> list[dict]:
    rows = []
    for e in session.query(Edge).filter_by(rel="RIVAL_OF"):
        a, b = claim_card(session, e.src), claim_card(session, e.dst)
        if not a or not b:
            continue
        alt, orth = (a, b) if a["stance"] != "orthodox" else (b, a)
        rows.append({"topic": alt["topic"] or orth["topic"] or alt["text"][:60], "alternative": alt, "orthodox": orth})
    return sorted(rows, key=lambda r: r["topic"])
