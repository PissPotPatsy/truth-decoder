"""Merge the research collectors' files into seed/library.json, the app's read-only library.

    python scripts/build_library.py path/to/folder/of/json [-o seed/library.json]

Every file holds people, works and claims in the collectors' format. The same input always gives the same bytes.
Corrections made by hand (joined names, reworded lines, entries to leave out, DOI records with no summary to read) are in
library_fixes.json next to this file, so a rebuild keeps them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.sites import fold  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "seed" / "library.json"
FIXES = HERE / "library_fixes.json"
SIDES = ["alternative", "mainstream", "neutral"]
KINDS = ["paper", "preprint", "book", "chapter", "report", "dataset", "article", "video", "podcast", "talk"]
STATUSES = ["retracted", "withdrawn", "corrected", "ok"]  # the most cautious first; only what a publisher or author has recorded
REVIEWS = ["self_published", "preprint", "media", "book", "peer_reviewed"]  # the same
EVIDENCE_TYPES = ["replicated", "measurement", "analysis", "primary_text", "argument", "testimony"]
MAX_AUTHORS = 8

# ---------------------------------------------------------------- was the work itself read?

UNREAD = re.compile(
    r"(not|n't) (yet )?(been )?(read|opened|seen|watched|heard)|no (readable )?abstract|general knowledge|background knowledge|(bibliographic|catalogue|library|registry) record|"
    r"record (only|confirmed|listing)|list(ing)? page|listings? (only|opened|confirmed|seen|was read)|only the (record |listing)|index|only as a|seen (only|in|through|on)|"
    r"known (here )?(only|from|through)|rests? on the title|(taken|drawn|general and|only) from the title|title (states|is the only)|publisher page|seller|author page|not assessed|"
    r"confirmed (in|through|from) (the )?(openalex|holmyard|bull|quack|19|goodreads)|search (listing|results|quer)|reference list|secondary|press release confirms|"
    r"confirms? (the )?title|title,? (and|both|author|authors|channel|guests|date)|named (only|in)|citation", re.I)
OPENED = re.compile(
    r"abstract( was| only| page)? (read|opened)|abstract only read|crossref record and abstract|openalex abstract|read as (an abstract|reprinted)|page itself was opened|"
    r"(first|opening) (part|section)|opening of the abstract|that part was read|read in part|half of a long page|^(page |republished page |index )?opened$|text opened|"
    r"transcription|transcript|passages checked|scanned pamphlet read", re.I)
OPENED_BOOK = re.compile(r"text opened|transcription|passages checked|scanned pamphlet read", re.I)
SECOND_HAND = re.compile(r"summary (is|comes|rests|written|partly)[^.]* (general|background) knowledge|did not read|no (readable )?abstract (was|is|shown|seen|available)|abstract not available|"
                         r"no abstract seen|not the full post|read through (a third|retraction watch|the published)|third-party page|ai-made|not a transcript|garbled|index opened|transcript, not opened", re.I)
SPOKEN = {"video", "podcast", "talk"}


def was_read(w: dict, name: str, fixes: dict) -> bool:
    """True only when a collector says the abstract or text was read, or their file marks every work where it wasn't."""
    note, evidence = w["status_note"] or "", w["evidence"] or ""
    if any(fold(t) == fold(w["title"]) for t in fixes["record_only_titles"]) or SECOND_HAND.search(note):
        return False
    done = [c.strip(" .") for c in re.split(r"[.;,:] ", note + " ") if not re.search(r"\b(not|no)\b", c, re.I)]  # "the text was not opened" isn't a yes
    if any((OPENED_BOOK if w["kind"] == "book" else re.compile("transcript", re.I) if w["kind"] in SPOKEN else OPENED).search(c) for c in done):
        return True
    if w["kind"] in SPOKEN or not w["verified"] or UNREAD.search(note) or UNREAD.search(evidence):
        return False
    if w["doi"]:
        return clean_doi(w["doi"]).lower() not in fixes["no_public_abstract"]
    if w["kind"] == "book":  # a publisher's page describes a book; it isn't the book
        return bool(re.search(r"theoi|perse|gutenberg|sacred-texts|wikisource", w["url"] or ""))
    return name not in fixes["index_only_files"]


# ---------------------------------------------------------------- small cleaners

def clean_doi(d: str | None) -> str | None:
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", (d or "").strip(), flags=re.I)
    return d if re.match(r"^10\.\d{4,9}/\S+$", d) else None


def web(u: str | None) -> str | None:
    return u.strip() if u and re.match(r"^https?://\S+$", u.strip()) else None


def tidy(t: str | None) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    return re.sub(r"(?<!\.)\.\.$", ".", t)


def sentences(t: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.;!?])\s+(?=[A-Z0-9'\"(])", tidy(t)) if s]


# Notes on how a record was checked are for the collectors. The page says it once, in its own words.
PROCESS = re.compile(
    r"^checked:|crossref|openalex|bibliographic record|record (\(title|confirmed|did|seen)|catalogue record|registry|library record|list(ing)? (page|names|gives|only)|"
    r"title,? (and|author|authors|both|channel|guests|link|pages|given|taken|reconstructed|missing|and)|title (given|taken|reconstructed|seen|itself)|"
    r"summary|general knowledge|background knowledge|(was|were|not|page|video|audio|episode|itself was|pages?|text|entry|abstract|text\s) (yet )?(opened|read|heard|watched|seen|checked)|"
    r"not (read|opened|seen|checked|watched|heard|looked|researched)|abstract (only|read|opened|page)|read (as|in|through|only)|seen (only|in|through|on|at)|page (opened|confirmed|confirms|shows|gave|names|itself)|"
    r"publisher page|the page|this page|known (here )?(only|from|through)|confirmed (through|on|via|from|in)|citation (confirmed|seen)|"
    r"search (query|results|listing)|the url|byline|show name|names? (from|partly|are)|initials|first name|surnames?|author list|date (taken|from|is|shown|read)|"
    r"year (from|taken|inferred|not|comes|is|as|unsettled|worked)|the (year|date) (comes|is)|(no|undated|dated) (date|on|page|web|;)|undated|release year|marked verified|"
    r"number,? (and|guests)|opened|catalogue|record seen|isbn|dataset? is|by the researcher|source for title|edition details|listed (on|in|by)|"
    r"goodreads|bookseller|seller|bookowl|librarything|wikipedia|atlantipedia|not found|was found|not confirmed|unconfirmed|not established|not settled|should be checked|"
    r"supported here|the pages|on the page|transcript|probe ministries|hostile|upload|probably (reymond|filippo)|editors are|descriptive title|title and|part read|assumed|"
    r"the record|online transcription|from memory|numbers were|recheck|the two titles|in this (search|session)|place inferred|see also|first posted|likely\.|could not be", re.I)
KEEP = re.compile(r"retract|correct(ed|ion|igend)|errat|withdr|challeng|disput|criticis|commented|comments? (and|by|on|in|are|10)|reply|replied|repl(y|ies)|response|rebut|dissent|disagree|"
                  r"not peer|isn't peer|preprint|conference|proceedings|patent|draft|fiction|novel|superseded|overtaken|later (work|test|dat|redat|field)|reversed|refuted|editors|"
                  r"foreword|author'?s own|journal is|journal devoted|single-blind|proponent|own team|suspended|moderated|open (peer )?review|contractor|official|thesis", re.I)


def public_note(note: str, fixes: dict) -> str:
    out = []
    for pat, to in fixes["note_text"]:
        note = re.sub(pat, to, note)
    for s in sentences(note):
        if PROCESS.search(s) and not KEEP.search(s):
            continue
        if re.search(r"general knowledge|background knowledge|summary|confirm before|should be checked|not opened|did not read", s, re.I):
            continue
        out.append(re.sub(r"^Checked: .*?\.\s*", "", s))
    return tidy(" ".join(out))


def own_journal(venue: str | None, fixes: dict) -> str:
    v = fold(venue)
    return next((n for k, n in fixes["own_journals"].items() if v == fold(k) or v.startswith(fold(k) + " ")), "")


def text_id(prefix: str, *parts) -> str:
    return f"{prefix}-{hashlib.sha1('|'.join(str(p) for p in parts).encode()).hexdigest()[:10]}"


# ---------------------------------------------------------------- people

SMALL = {"van", "von", "de", "der", "den", "di", "la", "le", "del", "of", "the"}


def split_name(raw: str) -> tuple[list[str], str]:
    """('christopher', 'r'), 'moore' from 'Christopher R. Moore', 'Moore, Christopher R.' or 'C. R. Moore'."""
    raw = re.sub(r"\(.*?\)", "", raw)
    if raw.count(",") == 1:
        last, first = raw.split(",")
        raw = f"{first} {last}"
    parts = fold(raw).split()
    parts = [p for p in parts if p not in {"dr", "prof", "phd", "jr", "sr"}]
    return (parts[:-1], parts[-1]) if parts else ([], "")


def same_name(a: tuple[list[str], str], b: tuple[list[str], str]) -> bool:
    """Same surname, and given names that agree as far as both go ('C. R.' and 'Christopher', not 'Robert' and 'Richard')."""
    if a[1] != b[1] or not a[0] or not b[0]:
        return False
    ga, gb = [x for x in a[0] if x not in SMALL], [x for x in b[0] if x not in SMALL]
    if not ga or not gb:
        return False
    return all(x == y or ((len(x) == 1 or len(y) == 1) and x[0] == y[0]) for x, y in zip(ga, gb))


class People:
    def __init__(self, fixes):
        self.fixes, self.rows, self.exact, self.by_last = fixes, {}, {}, {}

    def canonical(self, name: str) -> list[str]:
        n = tidy(name)
        n = self.fixes["same_person"].get(n, n)
        return n if isinstance(n, list) else [n]

    def add(self, p: dict):
        names = self.canonical(p["name"])
        for name in names:
            row = self.rows.setdefault(name, {"name": name, "also": set(), "role": [], "views": [], "relation": [], "links": []})
            if len(names) > 1:  # a joint entry says nothing about each of them
                continue
            if tidy(p["name"]) != name:
                row["also"].add(tidy(p["name"]))
            for k in ("role", "views", "relation"):
                v = self.clean(p[k] or "", k)
                if v and fold(v) not in {fold(x) for x in row[k]}:
                    row[k].append(v)
            u = web(p["source_url"])
            if u and u not in row["links"]:
                row["links"].append(u)

    def clean(self, t: str, key: str) -> str:
        t = tidy(t)
        for pat, to in self.fixes["people_text"][key]:
            t = re.sub(pat, to, t)
        t = re.sub(r"[;,]$", ".", tidy(re.sub(r"^[\s;,.]+", "", t)))
        return t[:1].upper() + t[1:]

    def finish(self) -> list[dict]:
        out = []
        for name in sorted(self.rows, key=lambda n: (split_name(n)[1], fold(n))):
            r = self.rows[name]
            pid = re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-") or text_id("person", name)
            row = {"id": pid, "name": name, "role": max(r["role"], key=lambda x: (len(x), x), default=""), "views": sorted(r["views"], key=lambda v: (-len(v), v)),
                   "relation": sorted(r["relation"], key=lambda v: (-len(v), v)), "links": sorted(r["links"])}
            if r["also"]:
                row["also"] = sorted(r["also"])
            for spelling in (name, *r["also"]):
                self.exact[fold(spelling)] = pid
                g = split_name(spelling)
                self.by_last.setdefault(g[1], []).append((g, pid))
            out.append(row)
        ids = Counter(x["id"] for x in out)
        assert max(ids.values(), default=1) == 1, [k for k, n in ids.items() if n > 1]
        return out

    def find(self, name: str) -> list[str]:
        """The people an author line means, or none when it could be more than one."""
        found = []
        for n in self.canonical(name):
            pid = self.exact.get(fold(n)) or self.exact.get(fold(re.sub(r"\(.*?\)", "", n)))
            if not pid:
                g = split_name(n)
                hits = {p for h, p in self.by_last.get(g[1], []) if same_name(g, h)}
                pid = hits.pop() if len(hits) == 1 else None
            if pid and pid not in found:
                found.append(pid)
        return found


# ---------------------------------------------------------------- works

def title_key(t: str) -> str:
    return re.sub(r"^(retracted|withdrawn|corrected)( article)? ", "", fold(t))


def base_title(t: str) -> str:
    return fold(re.split(r":| \(", t)[0])


def similar(a: str, b: str) -> bool:
    a, b = title_key(a), title_key(b)
    return a == b or (min(len(a), len(b)) > 12 and (a.startswith(b) or b.startswith(a))) or SequenceMatcher(None, a, b).ratio() >= 0.72


def episode(w: dict) -> tuple | None:
    """('joe rogan experience', '725'): the same episode, whoever is listed first and however it is titled."""
    m = re.match(r"(.*?)#0*(\d+)", w["title"]) if w["kind"] in SPOKEN else None
    if not m:
        return None
    show = fold(m[1])
    return (fold(re.split(r"[,;(]", w["venue"] or "")[0]) if show in ("", "episode") else show, m[2])


SEQUEL = re.compile(r"\b(part|reply|comment|review|vol(ume)?|[ivx]+|\d+)\b")


def same_work(a: dict, b: dict) -> bool:
    if episode(a) or episode(b):
        return episode(a) == episode(b)
    da, db = (clean_doi(x["doi"]) or "" for x in (a, b))
    if da and db:
        return da.lower() == db.lower() and similar(a["title"], b["title"])
    if (a["kind"] in SPOKEN) != (b["kind"] in SPOKEN):
        return False
    if a["year"] and b["year"] and abs(a["year"] - b["year"]) > (1 if "book" in (a["kind"], b["kind"]) else 0):
        return False
    la, lb = ([split_name(n)[1] for n in x["authors"]] for x in (a, b))
    book = a["kind"] == b["kind"] == "book"
    if la and lb and la[0] != lb[0] and not (book and set(la) & set(lb)):  # co-authors of a book get listed in either order
        return False
    ka, kb = sorted((title_key(a["title"]), title_key(b["title"])), key=len)
    if ka == kb:
        return True
    if not la or not lb or a["kind"] != b["kind"]:
        return False
    if book:
        return base_title(a["title"]) == base_title(b["title"])
    return a["year"] == b["year"] is not None and len(ka) > 18 and kb.startswith(ka + " ") and not SEQUEL.search(kb[len(ka):])


def merge_works(entries: list[dict], people: People, fixes: dict) -> list[dict]:
    buckets: dict[str, list[list[dict]]] = {}
    groups: list[list[dict]] = []
    for w in entries:
        keys = {base_title(w["title"]), title_key(w["title"])[:18], (clean_doi(w["doi"]) or "").lower(), " ".join(episode(w) or ())} - {""}
        joined = next((set(j) for j in fixes["same_work"] if w["title"] in j), set())
        keys |= {f"joined {t}" for t in joined}
        home = next((g for k in sorted(keys) for g in buckets.get(k, []) if any(same_work(w, x) or x["title"] in joined for x in g)), None)
        if home is None:
            home = []
            groups.append(home)
        home.append(w)
        for k in keys:
            if not any(g is home for g in buckets.setdefault(k, [])):
                buckets[k].append(home)
    out = [one_work(g, people, fixes) for g in groups]
    shared = Counter((x.get("doi") or "").lower() for x in out)
    for x in out:  # one DOI can cover a whole comments section: then the title tells its papers apart
        doi = (x.get("doi") or "").lower()
        x["id"] = text_id("W", doi) if doi and shared[doi] == 1 else text_id("W", doi, title_key(x["title"]), x["year"] if not doi else "", x["authors"][0] if x["authors"] and not doi else "")
    assert len({x["id"] for x in out}) == len(out), [k for k, n in Counter(x["id"] for x in out).items() if n > 1]
    return out


def most(values, order=None):
    """The value most entries give; between equals, the more cautious one, or the smallest."""
    c = Counter(v for v in values if v not in (None, ""))
    if not c:
        return None
    return min(c, key=lambda v: (-c[v], order.index(v) if order else str(v)))


def plain_case(t: str) -> str:
    """'VANCE T. HOLLIDAY' as some registries print it."""
    return t if not (t.isupper() and len(re.findall(r"\w{3,}", t)) > 1) else t.title()


RENAMED = {"CLM-THOTH-002": "CLM-THOTH-003"}  # the claim changed meaning after the collectors tagged it


def one_work(g: list[dict], people: People, fixes: dict) -> dict:
    g = sorted(g, key=lambda w: (not w["_read"], not w["verified"], -len(w["claim"] or ""), w["_file"], w["title"]))
    best = g[0]
    for w in g:  # collectors marked "disputed" far more often on one side and usually gave no reason; any note stays, and replies sit with the claims
        if w["status"] == "disputed":
            w["status"] = "ok"
    status = min((w["status"] for w in g), key=STATUSES.index)
    note = max((public_note(w["status_note"] or "", fixes) for w in g if w["status"] == status), key=lambda n: (len(n), n))
    authors_from = max(g, key=lambda w: (len([a for a in w["authors"] if not re.match(r"(and |et al)", a, re.I)]), w is best))
    authors, more = [], False
    for a in authors_from["authors"]:
        a = tidy(re.sub(r"\s*\((host|joins later|guest|editor|eds?\.?|3D model|attribution inferred[^)]*|reviewer not shown[^)]*)\)", "", a, flags=re.I))
        if re.match(r"(and |et al)", a, re.I):
            more = True
        elif a:
            authors.append(plain_case(a))
    named = []
    for w in g:
        for a in w["authors"]:
            named += [p for p in people.find(a) if p not in named]
    doi = most(clean_doi(w["doi"]) for w in g)
    url = next((web(w["url"]) for w in g if web(w["url"])), None)
    url = fixes["links"].get(url, url)
    venue = max((tidy(w["venue"]) for w in g if w["venue"]), key=lambda v: (v == tidy(best["venue"]), len(v), v), default="")
    venue = re.sub(r"\bunknown\b", "", venue).strip()
    title = tidy(re.sub(r"^RETRACTED:\s*", "", best["title"]))
    title = plain_case(title).capitalize() if title.isupper() else title
    row = {"title": title, "authors": authors[:MAX_AUTHORS], "year": most(w["year"] for w in g), "kind": most((w["kind"] for w in g), KINDS),
           "venue": venue, "doi": doi, "url": url or f"https://doi.org/{doi}", "review": min((w["review"] for w in g), key=REVIEWS.index),
           "status": status, "side": most((w["side"] for w in g), ["neutral", "mainstream", "alternative"]), "basis": "read" if best["_read"] else "record",
           "confirmed": any(w["verified"] for w in g), "claim": reworded(best["claim"], fixes["claim_text"]), "people": sorted(named)}
    by = [(people.find(a) + [None])[0] for a in authors[:MAX_AUTHORS]]
    if any(by):  # which author line is whose page
        row["by"] = by
    if best["_read"]:
        row["evidence"], row["evidence_type"] = reworded(best["evidence"], fixes["claim_text"]), best["evidence_type"]
    journal = own_journal(venue, fixes)
    if journal:
        note = tidy(" ".join(s for s in sentences(note) if not re.search(r"journal is (run|issued)|journal devoted", s, re.I)))
        row["journal_note"] = journal
    if note:
        row["note"] = note
    if url in fixes["dead_links"]:
        row["link_dead"] = True
    if more or len(authors) > MAX_AUTHORS:
        row["more_authors"] = True
    for k in ("app_claims", "places"):
        v = sorted({RENAMED.get(tidy(x), tidy(x)) for w in g for x in w[k] if tidy(x)})
        if v:
            row[k] = v
    return {k: v for k, v in row.items() if v not in (None, "", []) or k in ("year", "authors")}


# ---------------------------------------------------------------- claims

def reworded(t: str | None, rules: list) -> str:
    t = tidy(t)
    for pat, to in rules:
        t = tidy(re.sub(pat, to, t))
    return t


def reply(r: dict | None, fixes: dict) -> dict | None:
    if not r or not tidy(r.get("text")):
        return None
    t = reworded(r["text"], fixes["reply_text"])
    if not t:
        return None
    return {"text": t, **({"url": web(r.get("url"))} if web(r.get("url")) else {})}


def link_key(url: str) -> str:
    """One key for a DOI or a page, however its address is written."""
    doi = re.search(r"10\.\d{4,9}/[^\s?#]+", url)
    return doi[0].lower().rstrip("/") if doi else re.sub(r"^https?://(www\.|mail\.)?", "", url).split("#")[0].rstrip("/").lower()


def keys_of(w: dict) -> set[str]:
    return {link_key(u) for u in (w["url"], w.get("doi")) if u}


def build(folder: Path, fixes: dict) -> dict:
    entries, claims, people = [], [], People(fixes)
    files = sorted(folder.glob("*.json"))
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        for kind in ("people", "works", "claims"):
            for i, x in enumerate(d[kind]):
                key = x.get("title") or x.get("name") or x.get("text")
                edit = fixes["edits"].get(f"{f.stem}|{kind}|{key}")
                if edit is None:
                    x = dict(x)
                elif edit == "drop":
                    continue
                else:
                    fixes.setdefault("_used", set()).add(f"{f.stem}|{kind}|{key}")
                    x = {**x, **edit}
                if edit == "drop":
                    continue
                if kind == "people":
                    people.add(x)
                elif kind == "works":
                    entries.append({**x, "_file": f.stem, "_read": was_read(x, f.stem, fixes)})
                else:
                    claims.append((f.stem, x))
    entries += [{**x, "_file": "added", "_read": was_read(x, "added", fixes)} for x in fixes["add"]["works"]]
    rows = people.finish()
    works = merge_works(entries, people, fixes)
    by_file: dict[tuple, str] = {}
    by_title = {}
    for w in works:
        by_title.setdefault(title_key(w["title"]), w["id"])
    for e in entries:  # a merged entry may have had its own wording of the title
        k = title_key(e["title"])
        if k not in by_title:
            hit = next((w["id"] for w in works if (w.get("doi") and w["doi"] == clean_doi(e["doi"]) and similar(w["title"], e["title"]))
                        or base_title(w["title"]) == base_title(e["title"])), None)
            if hit:
                by_file[(e["_file"], k)] = hit
    merged: dict[str, dict] = {}
    for stem, c in claims:
        text = tidy(c["text"])
        row = merged.setdefault(fold(text), {"id": text_id("LC", fold(text)), "text": text, "proponents": [], "works": [], "reply": None, "answer": None, "app_claim": None})
        for name in c["proponents"]:
            shown = tidy(name)
            pids = people.find(shown)
            shown = tidy(re.sub(r"\s*\(.*?\)$", "", shown)) if pids else shown
            if shown not in [p["name"] for p in row["proponents"]]:
                row["proponents"].append({"name": shown, **({"person": pids[0]} if len(pids) == 1 else {})})
        for t in c["works"]:
            wid = by_title.get(title_key(t)) or by_file.get((stem, title_key(t)))
            if wid and wid not in row["works"]:
                row["works"].append(wid)
        row["reply"] = row["reply"] or reply(c["best_reply"], fixes)
        row["answer"] = row["answer"] or reply(c["answer_to_reply"], fixes)
        row["app_claim"] = row["app_claim"] or RENAMED.get(c["already_in_app"], c["already_in_app"])
    page = Counter(k for w in works for k in keys_of(w))
    held = {k: w["id"] for w in works for k in keys_of(w) if page[k] == 1}  # a page that lists many works points to none of them
    for row in merged.values():  # the works a reply and its answer rest on belong with the claim too
        for r in (row["reply"], row["answer"]):
            wid = held.get(link_key(r["url"])) if r and r.get("url") else None
            if wid and wid not in row["works"]:
                row["works"].append(wid)
    works.sort(key=lambda w: (title_key(w["title"]), w["id"]))
    rows = [{k: v for k, v in r.items() if v} for r in rows]
    return {"version": 1, "people": rows, "works": works,
            "claims": sorted(({k: v for k, v in c.items() if v} for c in merged.values()), key=lambda c: (fold(c["text"]), c["id"]))}


def dump(data: dict) -> str:
    """One entry a line, so a change to one work shows as one line."""
    head = json.dumps({"version": data["version"]})[:-1]
    parts = [f'"{k}": [\n' + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in data[k]) + "\n]" for k in ("people", "works", "claims")]
    return f"{head}, {', '.join(parts)}}}\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    fixes = json.loads(FIXES.read_text(encoding="utf-8"))
    data = build(a.folder, fixes)
    a.out.write_text(dump(data), encoding="utf-8")
    used = fixes.get("_used", set())
    for k, v in fixes["edits"].items():
        if v != "drop" and k not in used:
            print("This correction matched nothing:", k)
    print(f"{len(data['works'])} works, {len(data['people'])} people, {len(data['claims'])} claims in {a.out}")
    for k in ("side", "basis", "kind", "status"):
        print(f"  {k}:", ", ".join(f"{n} {c}" for n, c in Counter(w[k] for w in data["works"]).most_common()))


if __name__ == "__main__":
    main()
