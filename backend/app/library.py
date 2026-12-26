"""The library: published work by the people whose claims the app follows, by those who work with them, and by those who
answer them. It ships as one read-only file (seed/library.json, made by scripts/build_library.py), is read on first use,
and stays in memory. Nothing here is evidence: it never touches a claim's evidence, verdict or grade."""
from __future__ import annotations

import json
import re
import threading
from collections import Counter
from pathlib import Path

from app.sites import fold

PATH = Path(__file__).resolve().parents[1] / "seed" / "library.json"
SIDES = ("alternative", "mainstream", "neutral")
KINDS = ("paper", "preprint", "book", "chapter", "report", "dataset", "article", "video", "podcast", "talk")
STATUSES = ("ok", "corrected", "retracted", "withdrawn")
BASES = ("read", "record")
STRENGTH = {k: i for i, k in enumerate(("replicated", "measurement", "analysis", "primary_text", "argument", "testimony"))}
FACETS = ("side", "kind", "status", "basis")

_lock = threading.Lock()
_loaded: Library | None = None


class Library:
    def __init__(self, data: dict):
        self.works, self.people, self.claims = data["works"], data["people"], data["claims"]
        self.person = {p["id"]: p for p in self.people}
        self.claim = {c["id"]: c for c in self.claims}
        self.work = {w["id"]: w for w in self.works}
        self.works_by: dict[str, list] = {p["id"]: [] for p in self.people}
        self.claims_by: dict[str, list] = {p["id"]: [] for p in self.people}
        name = lambda pid: " ".join([self.person[pid]["name"], *self.person[pid].get("also", [])])  # noqa: E731
        self.text: dict[str, str] = {}
        for w in self.works:
            for pid in w.get("people", []):
                self.works_by[pid].append(w)
            self.text[w["id"]] = fold(" ".join([w["title"], *w["authors"], *map(name, w.get("people", [])), w.get("venue", ""), w.get("claim", ""), w.get("evidence", ""),
                                                w.get("note", ""), *w.get("places", []), w.get("doi", ""), str(w["year"] or "")]))
        for c in self.claims:
            for p in c["proponents"]:
                if p.get("person"):
                    self.claims_by[p["person"]].append(c)
            self.text[c["id"]] = fold(" ".join([c["text"], *(p["name"] for p in c["proponents"]), *(r["text"] for r in (c.get("reply"), c.get("answer")) if r)]))
        for p in self.people:
            self.text[p["id"]] = fold(" ".join([name(p["id"]), p.get("role", ""), *p.get("views", []), *p.get("relation", [])]))
        self.title = {**{w["id"]: fold(w["title"]) for w in self.works}, **{c["id"]: fold(c["text"]) for c in self.claims}, **{p["id"]: fold(name(p["id"])) for p in self.people}}


def load() -> Library:
    global _loaded
    if _loaded is None:
        with _lock:
            if _loaded is None:
                _loaded = Library(json.loads(PATH.read_text(encoding="utf-8")))
    return _loaded


def _words(q: str | None) -> list[str]:
    return fold(q).split()[:8]


def _score(title: str, words: list[str], phrase: str) -> int:
    return 4 if title == phrase else 3 if phrase in title else 2 if all(w in title for w in words) else 1


def _found(lib: Library, rows: list[dict], q: str | None) -> list[dict]:
    """The rows that hold every word of q, best first; all of them, in their order, when q is empty."""
    words = _words(q)
    if not words:
        return [] if (q or "").strip() else rows  # punctuation alone finds nothing
    phrase = fold(q)
    hits = [(-_score(lib.title[r["id"]], words, phrase), i, r) for i, r in enumerate(rows) if all(w in lib.text[r["id"]] for w in words)]
    return [r for _, _, r in sorted(hits, key=lambda h: h[:2])]


def _newest(w: dict):
    return (-(w["year"] or -9999), w["title"])


def _strongest(w: dict):
    """What was read before what wasn't, then by the kind of evidence, never by the venue."""
    return (w["basis"] != "read", w["status"] in ("retracted", "withdrawn"), STRENGTH.get(w.get("evidence_type"), 9), *_newest(w))


def _work(lib: Library, w: dict) -> dict:
    by = w.get("by") or []
    out = {k: v for k, v in w.items() if k not in ("by", "authors", "people")}
    out["authors"] = [{"name": a, **({"id": by[i]} if i < len(by) and by[i] else {})} for i, a in enumerate(w["authors"])]
    listed = {x for x in by if x}
    out["also_by"] = [{"id": p, "name": lib.person[p]["name"]} for p in w.get("people", []) if p not in listed]
    return out


def works(q: str | None = None, person: str | None = None, side: str | None = None, claim: str | None = None, kind: str | None = None, status: str | None = None,
          basis: str | None = None, limit: int = 30, offset: int = 0) -> dict:
    """Works that match every filter. `claim` is one of the library's own claims (LC-...) or one or more of
    the app's (CLM-..., with commas between), so a claim and its rival can be read together.
    A search lists the best matches first, a claim its strongest kind of evidence first, and anything else the newest first."""
    lib = load()
    if q in lib.work:  # a link to one work
        return {"total": 1, "limit": limit, "offset": offset, "items": [_work(lib, lib.work[q])][offset:], "facets": {f: {lib.work[q][f]: 1} for f in FACETS}}
    rows = lib.works_by.get(person, []) if person else lib.works
    if claim and claim in lib.claim:
        ids = set(lib.claim[claim].get("works", []))
        rows = [w for w in rows if w["id"] in ids]
    elif claim:
        asked = set(claim.split(","))
        rows = [w for w in rows if asked.intersection(w.get("app_claims", ()))]
    rows = _found(lib, sorted(rows, key=_strongest if claim else _newest), q)
    want = {k: v for k, v in (("side", side), ("kind", kind), ("status", status), ("basis", basis)) if v}
    facets = {f: Counter(w[f] for w in rows if all(w[k] == v for k, v in want.items() if k != f)) for f in FACETS}
    hits = [w for w in rows if all(w[k] == v for k, v in want.items())]
    order = {"side": SIDES, "kind": KINDS, "status": STATUSES, "basis": BASES}
    return {"total": len(hits), "limit": limit, "offset": offset, "items": [_work(lib, w) for w in hits[offset:offset + limit]],
            "facets": {f: {k: facets[f][k] for k in order[f] if facets[f][k]} for f in FACETS}}


def _person_row(lib: Library, p: dict) -> dict:
    return {"id": p["id"], "name": p["name"], "role": p.get("role", ""), "view": (p.get("views") or [""])[0], "works": len(lib.works_by[p["id"]]), "claims": len(lib.claims_by[p["id"]])}


def people(q: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    """Everyone in the library, those with the most work listed first."""
    lib = load()
    rows = _found(lib, sorted(lib.people, key=lambda p: -len(lib.works_by[p["id"]])), q)
    return {"total": len(rows), "limit": limit, "offset": offset, "items": [_person_row(lib, p) for p in rows[offset:offset + limit]]}


def _claim(lib: Library, c: dict) -> dict:
    sides = Counter(lib.work[w]["side"] for w in c.get("works", []))
    return {**{k: c.get(k) for k in ("id", "text", "proponents", "reply", "answer", "app_claim")}, "works": sum(sides.values())}


def claims(q: str | None = None, person: str | None = None, app_claim: str | None = None, limit: int = 30, offset: int = 0) -> dict:
    lib = load()
    rows = lib.claims_by.get(person, []) if person else lib.claims
    rows = [lib.claim[q]] if q in lib.claim else _found(lib, [c for c in rows if not app_claim or c.get("app_claim") == app_claim], q)
    return {"total": len(rows), "limit": limit, "offset": offset, "items": [_claim(lib, c) for c in rows[offset:offset + limit]]}


def person(pid: str) -> dict | None:
    """One person: their view, who they publish with, and the claims they argue for. Their works come from works(person=...)."""
    lib = load()
    p = lib.person.get(pid)
    if p is None:
        return None
    shared = Counter(x for w in lib.works_by[pid] for x in w.get("people", []) if x != pid)
    return {**{k: p.get(k, []) for k in ("views", "relation", "links", "also")}, **_person_row(lib, p),
            "publishes_with": [{"id": x, "name": lib.person[x]["name"], "works": n} for x, n in sorted(shared.items(), key=lambda kv: (-kv[1], lib.person[kv[0]]["name"]))[:12]],
            "claims": [_claim(lib, c) for c in lib.claims_by[pid]]}


def search(q: str) -> list[tuple[int, dict]]:
    """For the search across the whole app: people, claims and works, each with a score."""
    lib = load()
    words, phrase = _words(q), fold(q)
    out = []
    for kind, rows in (("person", lib.people), ("claim", lib.claims), ("work", lib.works)):
        for r in _found(lib, rows, q):
            score = _score(lib.title[r["id"]], words, phrase) + {"person": 0.4, "claim": 0.2, "work": 0}[kind]
            if kind == "person":
                item = {"id": r["id"], "title": r["name"], "text": (r.get("views") or [""])[0], "route": f"#/library/person/{r['id']}", "meta": {"what": kind}}
            elif kind == "claim":
                item = {"id": r["id"], "title": r["text"], "text": "", "route": f"#/library/claims/{r['id']}", "meta": {"what": kind, "who": ", ".join(p["name"] for p in r["proponents"][:3])}}
            else:
                item = {"id": r["id"], "title": r["title"], "text": r.get("claim", ""), "route": f"#/library/work/{r['id']}",
                        "meta": {"what": kind, "year": r["year"], **{k: r[k] for k in ("side", "kind", "status", "basis", "confirmed")}}}
            out.append((score, item))
    return out
