"""Check stored sources against OpenAlex: DOI resolves to the right work, year matches, not retracted."""
import re
from datetime import datetime, timezone

from app.models import EvidenceItem, Source
from app.scholarly import ScholarlyError

SEARCHABLE = {"peer_review", "review", "replication", "consensus_review", "conference", "comment", "preprint",
              "book_specialist", "retraction", "gov_report", "dataset", "lab_report"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) >= 3}


def title_match(found: str, stored: str) -> float:
    """Word overlap between two titles, scored against the longer one, so a short unrelated title
    can't match by being contained in the other. Journal details in brackets at the end are ignored."""
    a, b = _tokens(_clean_title(found)), _tokens(_clean_title(stored))
    if not a or not b:
        return 0.0
    # One title is the other's main title, without the subtitle after the colon.
    main_a, main_b = _tokens(_clean_title(found).split(":")[0]), _tokens(_clean_title(stored).split(":")[0])
    if len(a) >= 2 and len(b) >= 2 and (a == main_b or b == main_a):
        return 0.9
    overlap = len(a & b)
    shorter = min(len(a), len(b))
    if shorter >= 4 and overlap / shorter >= 0.9:
        return 0.9  # one title is the other minus a subtitle or series detail
    return overlap / max(len(a), len(b))


def _clean_title(title: str) -> str:
    """Drop trailing bracketed journal details such as '(Geology 33(8):665-668)', keeping parts of the
    real title such as '(YDIH)'. Handles nested brackets."""
    t = (title or "").strip()
    while t.endswith(")"):
        depth, i = 0, len(t) - 1
        while i >= 0:
            depth += {")": 1, "(": -1}.get(t[i], 0)
            if depth == 0:
                break
            i -= 1
        group = t[i:]
        if i < 0 or not re.search(r"\d", group):
            break
        t = t[:i].rstrip()
    return t


def _crossref_retracted(scholarly, doi: str) -> bool:
    try:
        return scholarly.crossref_retracted(doi)
    except (ScholarlyError, AttributeError):
        return False  # a second opinion only; OpenAlex remains the primary check


def downgrade_evidence(session, source_id: str) -> int:
    """Drop the evidence from a retracted source to tier 6."""
    n = 0
    for ev in session.query(EvidenceItem).filter_by(source_id=source_id):
        if ev.tier != 6 or not (ev.checks or {}).get("retracted"):
            ev.tier = 6
            ev.checks = {**(ev.checks or {}), "retracted": True}
            n += 1
    return n


def _can_be_looked_up(session, src: Source) -> bool:
    """A source a person filed without a DOI, but with a link or a page reference."""
    return (src.source_id.startswith("S-usr-") and not src.doi and bool(
        src.url or session.query(EvidenceItem).filter(EvidenceItem.source_id == src.source_id, EvidenceItem.locator.isnot(None)).first()))


def verify_sources(session, scholarly, source_ids: list[str] | None = None, only_flagged: bool = False) -> dict:
    q = session.query(Source)
    if source_ids:
        q = q.filter(Source.source_id.in_(source_ids))
    if only_flagged:
        q = q.filter(Source.needs_verification.is_(True))
    report = {"checked": 0, "confirmed": 0, "mismatched": 0, "retracted": 0, "suggested": 0, "not_found": 0,
              "skipped": 0, "errors": 0, "items": []}
    now = datetime.now(timezone.utc)
    for src in q.order_by(Source.source_id).all():
        report["checked"] += 1
        try:
            if src.doi:
                found = scholarly.openalex_by_doi(src.doi)
                if found is None:
                    result, note = "not_found", "OpenAlex has no record of this DOI. Check it for typos."
                else:
                    score = title_match(found["title"], src.title)
                    year_ok = not (found["year"] and src.year and src.year > 0 and abs(found["year"] - src.year) > 1)
                    src.cited_by_count = found.get("cited_by_count")
                    src.external_ids = {**(src.external_ids or {}), **(found.get("external_ids") or {})}
                    is_notice = src.kind == "retraction"  # a notice is the retraction, not a retracted work
                    cr_retracted = False if is_notice else _crossref_retracted(scholarly, src.doi)
                    if is_notice:
                        src.needs_verification = False
                        result, note = "confirmed", "The retraction notice's DOI resolves in OpenAlex."
                    elif found["is_retracted"] or cr_retracted:
                        src.is_retracted = True
                        n = downgrade_evidence(session, src.source_id)
                        who = " and ".join(x for x, hit in (("OpenAlex", found["is_retracted"]), ("Crossref", cr_retracted)) if hit)
                        verb = "record" if " and " in who else "records"
                        result, note = "retracted", f"{who} {verb} a retraction. {n} evidence item(s) dropped to tier 6."
                    elif score >= 0.7 and year_ok:
                        src.needs_verification = False
                        result, note = "confirmed", "DOI, title and year match OpenAlex."
                    else:
                        src.needs_verification = True
                        why = "a different year" if score >= 0.7 else f'a different work: "{found["title"]}"'
                        result, note = "mismatched", f"The DOI resolves to {why}. Check the citation."
            elif src.kind in SEARCHABLE:
                hits = scholarly.search(_clean_title(src.title), per_page=3)["candidates"]
                best = max(hits, key=lambda h: title_match(h["title"], src.title), default=None)
                if best and best["doi"] and title_match(best["title"], src.title) >= 0.8 and (
                        not (best["year"] and src.year) or abs(best["year"] - src.year) <= 1):
                    src.external_ids = {**(src.external_ids or {}), "suggested_doi": best["doi"]}
                    result, note = "suggested", f"Likely DOI {best['doi']}. Confirm it before adding it to the source."
                else:
                    result, note = "not_found", "No confident match in OpenAlex."
            else:
                result, note = "skipped", "This kind of source isn't indexed in OpenAlex."
        except ScholarlyError as exc:
            report["errors"] += 1
            report["items"].append({"source_id": src.source_id, "result": "error", "note": str(exc)})
            if "rate-limiting" in str(exc):
                report["stopped_early"] = str(exc)
                break
            continue
        if result in ("skipped", "not_found") and src.needs_verification and _can_be_looked_up(session, src):
            src.needs_verification = False  # older versions flagged every source without a DOI, for good
        if result != "skipped":
            src.verified_at = now
            src.verify_note = note
        report[result] += 1
        report["items"].append({"source_id": src.source_id, "title": src.title, "result": result, "note": note})
        session.commit()  # don't hold the write lock while the next lookup is under way
    return report
