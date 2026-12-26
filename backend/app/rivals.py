"""Rival accounts: an alternative claim and the orthodox claim that answers the same question."""
from app.models import Claim, Edge, Verdict
from app.pipeline.trace import latest_graded


def latest_verdict(session, claim_id):
    return session.query(Verdict).filter_by(claim_id=claim_id).order_by(Verdict.version.desc()).first()


def shown_grade(v: Verdict | None) -> tuple:
    """A verdict's grade and confidence. A rejected answer has neither, though older versions stored them."""
    return (None, None) if v is None or v.status == "needs_review" else (v.grade, v.confidence)


def standing(session, claim_id: str, latest: Verdict | None) -> dict | None:
    """The verdict that counts, in short: the latest one, unless it was rejected or found no evidence."""
    v = latest if latest is None or shown_grade(latest)[0] else latest_graded(session, claim_id)
    return {"grade": v.grade, "confidence": v.confidence, "version": v.version, "judged_by": v.judged_by} if v else None


def latest_verdicts(session) -> dict:
    """The latest verdict of every claim, by claim id: one query, for pages that show the whole archive."""
    out: dict = {}
    for v in session.query(Verdict).order_by(Verdict.version.desc()):
        out.setdefault(v.claim_id, v)
    return out


def rival_ids(session, claim_id: str) -> list[str]:
    ids = [e.dst for e in session.query(Edge).filter_by(src=claim_id, rel="RIVAL_OF")]
    ids += [e.src for e in session.query(Edge).filter_by(dst=claim_id, rel="RIVAL_OF")]
    return list(dict.fromkeys(ids))


def claim_card(session, claim_id: str, verdicts: dict | None = None) -> dict | None:
    c = session.get(Claim, claim_id)
    if c is None:
        return None
    v = latest_verdict(session, claim_id) if verdicts is None else verdicts.get(claim_id)
    grade, confidence = shown_grade(v)
    return {"claim_id": c.claim_id, "text": c.text, "stance": c.stance, "topic": c.topic, "cluster": c.cluster,
            "grade": grade, "confidence": confidence, "last_graded": standing(session, claim_id, v),
            "needs_review": bool(v.needs_review) if v else False}


def rivals(session, claim_id: str) -> list[dict]:
    return [r for r in (claim_card(session, i) for i in rival_ids(session, claim_id)) if r]


def head_to_head(session, verdicts: dict | None = None) -> list[dict]:
    rows = []
    for e in session.query(Edge).filter_by(rel="RIVAL_OF"):
        a, b = claim_card(session, e.src, verdicts), claim_card(session, e.dst, verdicts)
        if not a or not b:
            continue
        alt, orth = (a, b) if a["stance"] != "orthodox" else (b, a)
        rows.append({"topic": alt["topic"] or orth["topic"] or alt["text"][:60], "alternative": alt, "orthodox": orth})
    return sorted(rows, key=lambda r: r["topic"])
