"""The anomaly ledger: observations that challenge a standard account, with every explanation on offer.

An anomaly stays on file after it is explained, so the ledger also shows where explanations held up,
and where the anomaly won and the consensus changed."""
import threading
from datetime import datetime, timezone

from app.models import Anomaly, Claim, Source
from app.rivals import latest_verdict, shown_grade

STATUSES = {
    "open": "Open: the observation stands and no explanation is accepted",
    "disputed_observation": "Disputed observation: whether the observation itself is real is contested",
    "partially_explained": "Partly explained: an explanation covers some of it, not all",
    "explained": "Explained: an ordinary explanation accounts for it",
    "overturned_consensus": "Overturned the consensus: the anomaly won and the standard account changed",
}
STATUS_ORDER = list(STATUSES)
EDITABLE = ("title", "field", "observation", "why_it_matters", "status", "status_note", "standard_explanations",
            "alternative_explanations", "would_settle", "claim_ids", "source_ids")


_write_lock = threading.Lock()  # so two anomalies logged at once can't be given the same id, nor one update undo another


class AnomalyError(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc)


def check_links(session, claim_ids, source_ids) -> None:
    missing = [c for c in claim_ids or [] if session.get(Claim, c) is None]
    missing += [s for s in source_ids or [] if session.get(Source, s) is None]
    if missing:
        raise AnomalyError(f"Unknown claim or source ids: {', '.join(missing)}.")


def to_dict(session, a: Anomaly, *, full: bool = True) -> dict:
    d = {"anomaly_id": a.anomaly_id, "title": a.title, "field": a.field, "observation": a.observation,
         "why_it_matters": a.why_it_matters, "status": a.status, "status_label": STATUSES.get(a.status, a.status),
         "status_note": a.status_note, "standard_explanations": a.standard_explanations or [],
         "alternative_explanations": a.alternative_explanations or [], "would_settle": a.would_settle,
         "claim_ids": a.claim_ids or [], "source_ids": a.source_ids or [], "has_checks": bool(a.checks),
         "created_by": a.created_by, "updated_at": a.updated_at.isoformat() if a.updated_at else None}
    if full:
        claims = []
        for cid in a.claim_ids or []:
            c = session.get(Claim, cid)
            if c:
                grade, confidence = shown_grade(latest_verdict(session, cid))
                claims.append({"claim_id": cid, "text": c.text, "stance": c.stance,
                               "grade": grade, "confidence": confidence})
        sources = []
        for sid in a.source_ids or []:
            s = session.get(Source, sid)
            if s:
                sources.append({"source_id": sid, "title": s.title, "authors": s.authors or [], "year": s.year, "doi": s.doi,
                                "url": s.url, "needs_verification": bool(s.needs_verification), "is_retracted": bool(s.is_retracted)})
        d.update({"claims": claims, "sources": sources, "checks": a.checks or [], "history": a.history or []})
    return d


def list_anomalies(session, status: str | None = None) -> list[dict]:
    q = session.query(Anomaly)
    if status:
        if status not in STATUSES:
            raise AnomalyError(f"Unknown status '{status}'. Use one of: {', '.join(STATUSES)}.")
        q = q.filter_by(status=status)
    rows = [to_dict(session, a, full=False) for a in q]
    return sorted(rows, key=lambda r: (STATUS_ORDER.index(r["status"]) if r["status"] in STATUSES else 9, r["title"]))


def summary(session) -> dict:
    counts = {k: 0 for k in STATUSES}
    for (st,) in session.query(Anomaly.status):
        counts[st] = counts.get(st, 0) + 1
    return {"total": sum(counts.values()), "by_status": counts}


def next_id(session, title: str) -> str:
    import re

    base = "ANOM-" + (re.sub(r"[^A-Z0-9]+", "-", title.upper()).strip("-")[:32] or "NEW")
    aid, n = base, 2
    while session.get(Anomaly, aid) is not None:
        aid, n = f"{base}-{n}", n + 1
    return aid


def create(session, data: dict, created_by: str = "user") -> dict:
    if data.get("status", "open") not in STATUSES:
        raise AnomalyError(f"Unknown status '{data.get('status')}'.")
    check_links(session, data.get("claim_ids"), data.get("source_ids"))
    with _write_lock:
        a = Anomaly(anomaly_id=data.get("anomaly_id") or next_id(session, data["title"]), created_by=created_by, updated_at=_now(),
                    **{k: data[k] for k in EDITABLE if data.get(k) is not None})
        a.history = [{"at": _now().isoformat(), "status": a.status or "open", "note": "Logged."}]
        session.add(a)
        session.commit()
    return to_dict(session, a)


def update(session, anomaly_id: str, changes: dict, note: str | None = None) -> dict:
    with _write_lock:  # read inside the lock too, or the later of two updates would undo the earlier
        return _update(session, anomaly_id, changes, note)


def _update(session, anomaly_id: str, changes: dict, note: str | None) -> dict:
    a = session.get(Anomaly, anomaly_id)
    if a is None:
        raise KeyError(anomaly_id)
    if "status" in changes and changes["status"] not in STATUSES:
        raise AnomalyError(f"Unknown status '{changes['status']}'.")
    check_links(session, changes.get("claim_ids"), changes.get("source_ids"))
    old = a.status
    for k in EDITABLE:
        if k in changes and changes[k] is not None:
            setattr(a, k, changes[k])
    if a.status != old or note:
        a.history = [*(a.history or []), {"at": _now().isoformat(), "status": a.status,
                                          "note": note or f"Status changed from {STATUSES.get(old, old).split(':')[0].lower()}."}]
    a.updated_at = _now()
    session.commit()
    return to_dict(session, a)


def run_checks(a_dict: dict) -> list[dict]:
    """Evaluate computed checks attached to an anomaly (alignment checks run through the sky engine)."""
    from app import sky

    out = []
    for spec in a_dict.get("checks") or []:
        if spec.get("kind") == "alignment":
            try:
                out.append({"kind": "alignment", "result": sky.alignment_check(spec)})
            except sky.SkyError as exc:
                out.append({"kind": "alignment", "error": str(exc)})
    return out
