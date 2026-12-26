"""Search everything the app holds, and keep subjects: places or topics researched across the archive and outside sources.

`search_all` looks through claims, the anomaly ledger, sites and objects, sources, evidence, the lexicon, skill analyses,
saved subjects and the library at once. Matching folds case and accents and needs every word, in any field of a record.

A subject is a saved search with a snapshot of what outside sources (Wikipedia, Wikidata, OpenAlex, Open Library, the
Internet Archive, Zenodo) held on it. Re-checking compares against everything seen before, so new papers, books, deposits
and newly listed sites or objects stand out.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

from app import library
from app.models import Analysis, Anomaly, Claim, EvidenceItem, LexiconEntry, Site, Source, Subject
from app.rivals import latest_verdict, shown_grade
from app.sites import fold

GROUPS = {
    "claims": "Claims", "anomalies": "Anomaly ledger", "sites": "Sites and monuments", "objects": "Objects, tools and devices",
    "sources": "Sources", "evidence": "Evidence", "lexicon": "Lexicon", "analyses": "Skill analyses", "subjects": "Saved subjects",
    "library": "Library",
}
OUTSIDE = ("papers", "books", "old_texts", "independent")


class SearchError(ValueError):
    """The search can't run as asked; the message says why."""


def _words(q: str) -> list[str]:
    return fold(q).split()[:8]


def _hit(words, *fields) -> bool:
    text = " ".join(fold(f) for f in fields if f)
    return all(w in text for w in words)


def _score(words, title: str, q: str) -> int:
    t = fold(title)
    phrase = fold(q)
    return (4 if t == phrase else 3 if phrase and phrase in t else 2 if all(w in t for w in words) else 1)


def snippet(text: str | None, words, width: int = 180) -> str:
    """A stretch of `text` around the first word that matches, cut at word boundaries."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= width:
        return text
    low = fold(text)
    at = -1
    for w in words:
        at = low.find(w)
        if at >= 0:
            break
    # fold() can shorten text (accents, punctuation); map back roughly by proportion
    start = 0 if at < 0 else max(0, int(at * len(text) / max(len(low), 1)) - width // 3)
    end = min(len(text), start + width)
    cut = text[start:end]
    if start > 0:
        cut = "…" + cut.split(" ", 1)[-1]
    if end < len(text):
        cut = cut.rsplit(" ", 1)[0] + "…"
    return cut


def _item(kind, id_, title, text, words, route, meta=None, score=1):
    return {"type": kind, "id": id_, "title": title, "snippet": snippet(text, words), "route": route, "meta": meta or {}, "_score": score}


def search_all(s, q: str, per_group: int = 8, groups: list[str] | None = None) -> dict:
    """Every kind of record that matches `q`, grouped, best matches first within each group."""
    q = (q or "").strip()[:200]
    words = _words(q)
    if not words:
        raise SearchError("Type a word or two to search for.")
    want = set(groups or GROUPS)
    out: dict[str, list] = {k: [] for k in GROUPS if k in want}
    totals: dict[str, int] = {}

    if "claims" in want:
        for c in s.query(Claim):
            if _hit(words, c.text, c.originator, c.origin_ref, c.topic, c.cluster, c.claim_id):
                out["claims"].append(_item("claim", c.claim_id, c.text, c.text, words, f"#/claim/{c.claim_id}",
                                           {"stance": c.stance, "topic": c.topic, "originator": c.originator},
                                           _score(words, c.text, q)))
    if "anomalies" in want:
        for a in s.query(Anomaly):
            alts = " ".join(str(x.get("text") or x.get("summary") or x) if isinstance(x, dict) else str(x)
                            for x in (a.standard_explanations or []) + (a.alternative_explanations or []))
            if _hit(words, a.title, a.field, a.observation, a.why_it_matters, alts, a.anomaly_id):
                out["anomalies"].append(_item("anomaly", a.anomaly_id, a.title, a.observation, words, f"#/anomalies/{a.anomaly_id}",
                                              {"status": a.status, "field": a.field}, _score(words, a.title, q)))
    for key, cat in (("sites", "site"), ("objects", "object")):
        if key not in want:
            continue
        query = s.query(Site).filter(Site.category == cat)
        for w in words[:6]:
            query = query.filter(Site.search_text.like(f"%{w}%"))
        totals[key] = query.count()
        rows = query.order_by(Site.curated.desc(), (Site.name == "").asc(), Site.orientation_count.desc(), Site.name.asc()).limit(200).all()
        for x in rows:
            body = (x.mainstream_reading or {}).get("summary") or x.notes or ", ".join(filter(None, [x.country, x.held_at, x.material]))
            out[key].append(_item(cat, x.site_id, x.name or "Unnamed", body, words, f"#/sites/{x.site_id}",
                                  {"kind": x.kind, "country": x.country, "status": x.status, "curated": x.curated, "held_at": x.held_at},
                                  _score(words, " ".join([x.name or "", *(x.alt_names or [])]), q) + (2 if x.curated else 0)))
    if "sources" in want:
        cited = {}
        for sid_, cid in s.query(EvidenceItem.source_id, EvidenceItem.claim_id):
            cited.setdefault(sid_, cid)
        for src in s.query(Source):
            if _hit(words, src.title, " ".join(src.authors or []), src.doi, src.source_id, str(src.year or "")):
                url = src.url or (f"https://doi.org/{src.doi}" if src.doi else None)
                out["sources"].append(_item("source", src.source_id, src.title, ", ".join((src.authors or [])[:3]), words,
                                            f"#/claim/{cited[src.source_id]}" if src.source_id in cited else (url or ""),
                                            {"year": src.year, "layer": src.layer, "url": url, "claim_id": cited.get(src.source_id)},
                                            _score(words, src.title, q)))
    if "evidence" in want:
        for ev in s.query(EvidenceItem):
            if _hit(words, ev.summary, ev.quote, ev.locator):
                out["evidence"].append(_item("evidence", ev.evidence_id, snippet(ev.summary, words, 110), ev.summary, words,
                                             f"#/claim/{ev.claim_id}", {"claim_id": ev.claim_id, "stance": ev.stance, "tier": ev.tier},
                                             _score(words, ev.summary, q)))
    if "lexicon" in want:
        for e in s.query(LexiconEntry):
            if _hit(words, e.esoteric, e.modern, e.note):
                out["lexicon"].append(_item("lexicon", str(e.id), f"{e.esoteric} → {e.modern}", e.note, words, "#/lexicon",
                                            {"is_real_science": e.is_real_science, "fit": e.fit}, _score(words, e.esoteric, q)))
    if "analyses" in want:
        for a in s.query(Analysis).order_by(Analysis.created_at.desc()).limit(2000):
            if _hit(words, a.title, a.report, a.skill):
                where = (f"#/sites/{a.site_id}" if a.site_id else f"#/claim/{a.claim_id}" if a.claim_id
                         else f"#/anomalies/{a.anomaly_id}" if a.anomaly_id else "#/skills")
                out["analyses"].append(_item("analysis", str(a.id), a.title or a.skill, a.report, words, where,
                                             {"skill": a.skill, "site_id": a.site_id, "claim_id": a.claim_id}, _score(words, a.title or "", q)))
    if "subjects" in want:
        for sub in s.query(Subject):
            if _hit(words, sub.query, sub.title, sub.notes):
                out["subjects"].append(_item("subject", sub.subject_id, sub.title or sub.query, sub.notes, words,
                                             f"#/subject/{sub.query}" + (f"?qid={sub.qid}" if sub.qid else ""),
                                             {"new": len(sub.new_items or []), "watch": sub.watch}, _score(words, sub.title or sub.query, q)))
    if "library" in want:
        out["library"] = [_item("library", x["id"], x["title"], x["text"], words, x["route"], x["meta"], score) for score, x in library.search(q)]

    result = []
    for key, items in out.items():
        items.sort(key=lambda x: -x["_score"])
        total = totals.get(key, len(items))
        for x in items:
            x.pop("_score", None)
        if key == "claims":
            for x in items[:per_group]:
                x["meta"]["grade"] = shown_grade(latest_verdict(s, x["id"]))[0]
        if total:
            result.append({"type": key, "label": GROUPS[key], "total": total, "items": items[:per_group]})
    return {"q": q, "groups": result, "total": sum(g["total"] for g in result)}


# ---------------------------------------------------------------- subjects

def subject_id(query: str) -> str:
    """One subject per wording of a query (case and accents aside)."""
    key = fold(query)
    slug = re.sub(r"[^a-z0-9]+", "-", fold(query))[:40].strip("-") or "subject"
    return f"SUBJ-{slug}-{hashlib.sha1(key.encode()).hexdigest()[:6]}"


def find_subject(s, query: str, qid: str | None = None) -> Subject | None:
    """The saved subject for this wording, however its id was made. A Wikidata id picks between subjects that share a name
    (the planet Mercury and the god), or takes one that has no id yet."""
    key = fold(query)
    same = [x for x in s.query(Subject.subject_id, Subject.query, Subject.qid).order_by(Subject.created_at) if key and fold(x.query) == key]
    if qid:
        same = [x for x in same if x.qid == qid] or [x for x in same if not x.qid]
    return s.get(Subject, same[0].subject_id) if same else None


def item_key(kind: str, item: dict) -> str | None:
    """A stable identity for an outside item, so a re-check can tell what is new."""
    v = item.get("id") or item.get("doi") or item.get("url") or item.get("title")
    return f"{kind}:{v}" if v else None


def outside_keys(outside: dict) -> list[str]:
    keys = []
    for kind in OUTSIDE:
        for it in outside.get(kind) or []:
            k = item_key(kind, it)
            if k:
                keys.append(k)
    return keys


def _local_sites(s, query: str, since=None) -> list[dict]:
    """Every atlas record for the query, newest first."""
    q = s.query(Site.site_id, Site.name, Site.category)
    for w in _words(query)[:6]:
        q = q.filter(Site.search_text.like(f"%{w}%"))
    if since is not None:
        q = q.filter(Site.first_seen > since)
    return [{"site_id": x.site_id, "name": x.name, "category": x.category} for x in q.order_by(Site.first_seen.desc())]


def _now():
    return datetime.now(timezone.utc)


def _aware(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def subject_dict(sub: Subject, full: bool = True) -> dict:
    out = {"subject_id": sub.subject_id, "query": sub.query, "qid": sub.qid, "title": sub.title or sub.query, "watch": sub.watch,
           "notes": sub.notes, "new_items": sub.new_items or [], "new_count": len(sub.new_items or []),
           "created_at": sub.created_at.isoformat() if sub.created_at else None,
           "checked_at": sub.checked_at.isoformat() if sub.checked_at else None}
    if full:
        out["snapshot"] = sub.snapshot or {}
    return out


def save_subject(s, query: str, qid: str | None, outside: dict, title: str | None = None, notes: str = "", watch: bool = True) -> dict:
    """Save a subject with what outside sources hold on it now. Saving again updates the notes and watch flag."""
    query = (query or "").strip()[:200]
    if not _words(query):
        raise SearchError("Give the subject a name.")
    if qid and not re.match(r"^Q\d+$", qid):
        raise SearchError("A Wikidata id looks like Q182324.")
    sub = find_subject(s, query, qid)
    now = _now()
    if sub is None:
        wp = (outside or {}).get("wikipedia") or {}
        sid = subject_id(query)
        if s.get(Subject, sid) is not None:  # another subject with this name
            sid = f"{sid}-{qid or 'other'}"
        sub = Subject(subject_id=sid, query=query, qid=qid or ((outside or {}).get("wikidata") or {}).get("qid"),
                      title=(title or wp.get("title") or query)[:200], new_items=[], watch=watch, notes=notes[:4000], created_at=now,
                      checked_at=now, snapshot={"outside": _slim(outside or {}), "seen": outside_keys(outside or {}),
                                                "sites_seen": [x["site_id"] for x in _local_sites(s, query)], "all_sites": True,
                                                "unread": [k for k in OUTSIDE if k in ((outside or {}).get("errors") or {})]})
        s.add(sub)
    else:
        sub.watch, sub.notes, sub.qid = watch, (notes or sub.notes or "")[:4000], sub.qid or qid
        if title:
            sub.title = title[:200]
    s.commit()
    return subject_dict(sub)


def _slim(outside: dict) -> dict:
    """What a snapshot keeps: everything but the error messages of that one check."""
    return {k: v for k, v in (outside or {}).items() if k != "errors"}


RETRY_HOURS = 6  # after a check that reached nothing


def check_subject(s, sub: Subject, outside: dict, keep_unseen: bool = False) -> dict:
    """Compare a fresh look at the outside sources (and the atlas) with everything seen before; mark what is new.
    A check nobody is watching passes keep_unseen, so what it finds adds to the marks already there instead of replacing them."""
    snap = dict(sub.snapshot or {})
    errors = (outside or {}).get("errors") or {}
    if all(k in errors for k in ("wikipedia", *OUTSIDE)):  # nothing was reached: this wasn't a check
        sub.snapshot = {**snap, "last_errors": errors, "tried_at": _now().isoformat()}
        s.commit()
        return subject_dict(sub)
    snap.pop("tried_at", None)
    seen = set(snap.get("seen") or [])
    fresh = outside_keys(outside)
    failed = set(errors)
    unread = snap.get("unread") or []  # sources never read so far: what they hold on first sight isn't new
    new = [k for k in fresh if k not in seen and k.split(":")[0] not in unread]
    since = _aware(sub.checked_at)
    sites_seen = set(snap.get("sites_seen") or [])
    # Older versions noted only 50 of a subject's records; for those, new means added since the subject was saved.
    new_sites = [x for x in _local_sites(s, sub.query, None if snap.get("all_sites") else _aware(sub.created_at)) if x["site_id"] not in sites_seen]
    new += [f"site:{x['site_id']}" for x in new_sites]
    shown = new_sites
    if keep_unseen:
        shown = new_sites + (snap.get("new_sites") or [])
        new = list(dict.fromkeys([*(sub.new_items or []), *new]))
    keep = _slim(outside)
    for k in failed:  # a source that failed this time keeps what it held last time
        if k in (snap.get("outside") or {}):
            keep[k] = snap["outside"][k]
    if not snap.get("all_sites"):
        sites_seen |= {x["site_id"] for x in _local_sites(s, sub.query)}
    snap.update({"outside": keep, "seen": sorted(seen | set(fresh)), "sites_seen": sorted(sites_seen | {x["site_id"] for x in new_sites}),
                 "all_sites": True, "unread": [k for k in unread if k in failed], "new_sites": shown[:50], "last_errors": errors,
                 "previous_check": since.isoformat() if since else None})
    sub.snapshot = snap
    sub.new_items = new
    sub.checked_at = _now()
    s.commit()
    return subject_dict(sub)


def due_subjects(s, days: int) -> list[Subject]:
    if days <= 0:
        return []
    now = _now()

    def tried(x):  # a check that reached nothing is tried again after a few hours, not every hour
        at = (x.snapshot or {}).get("tried_at")
        return at and (now - datetime.fromisoformat(at)).total_seconds() < RETRY_HOURS * 3600
    return [x for x in s.query(Subject).filter(Subject.watch.is_(True))
            if (x.checked_at is None or (now - _aware(x.checked_at)).days >= days) and not tried(x)]
