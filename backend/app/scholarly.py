"""Outside evidence: OpenAlex (literature), Semantic Scholar (citation contexts), Google Fact Check Tools.

Keys are optional except for fact-checks and are read from the environment at call time:
OPENALEX_API_KEY, SEMANTIC_SCHOLAR_API_KEY, GOOGLE_FACTCHECK_API_KEY.
"""
import html
import os
from urllib.parse import quote

import httpx


def _doi_path(doi: str) -> str:
    """Escape a DOI for use inside a URL path so it can't add queries or fragments."""
    return quote(doi.strip(), safe="/()._-;:<>[]")

OPENALEX = "https://api.openalex.org"
S2 = "https://api.semanticscholar.org/graph/v1"
FACTCHECK = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
CROSSREF = "https://api.crossref.org/works"
CR_FIELDS = "DOI,title,issued,type,container-title,author,is-referenced-by-count,abstract,URL"
CR_KIND = {"journal-article": "peer_review", "posted-content": "preprint", "proceedings-article": "conference",
           "book": "book_specialist", "monograph": "book_specialist", "book-chapter": "book_specialist", "edited-book": "book_specialist",
           "report": "gov_report", "dataset": "dataset", "peer-review": "comment"}
OA_FIELDS = "id,doi,display_name,publication_year,type,cited_by_count,is_retracted,abstract_inverted_index,primary_location,authorships"


class ScholarlyError(RuntimeError):
    """An outside service failed or needs configuration; the message says which and what to do."""


def rebuild_abstract(inverted: dict | None) -> str:
    """OpenAlex stores abstracts as {word: [positions]}; put the words back in order."""
    if not inverted:
        return ""
    slots = {}
    for word, positions in inverted.items():
        for p in positions:
            slots[p] = word
    return " ".join(slots[i] for i in sorted(slots))


def _strip_tags(text: str) -> str:
    import re

    return re.sub(r"\s+", " ", re.sub(r"<[^<>]+>", " ", text or "")).strip()


def _clean_abstract(raw: str) -> str:
    import re

    return re.sub(r"^(abstract|summary)\s*[:.]?\s*", "", _strip_tags(raw), flags=re.I)


def _plain(text):
    """Titles and venues arrive with HTML entities and tags (&amp;, <i>); show them as plain text."""
    return html.unescape(_strip_tags(text)).strip() if text else text


def crossref_to_candidate(item: dict) -> dict:
    doi = item.get("DOI")
    parts = ((item.get("issued") or {}).get("date-parts") or [None])[0]
    authors = [" ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name") for a in (item.get("author") or [])[:6] if a]
    return {"candidate_id": "cr:" + (doi or "")[:150], "title": _plain((item.get("title") or [None])[0]) or "(untitled)", "year": parts[0] if parts else None,
            "doi": doi, "url": f"https://doi.org/{doi}" if doi else item.get("URL"), "venue": _plain((item.get("container-title") or [None])[0]),
            "kind": CR_KIND.get(item.get("type"), "peer_review"), "authors": [a for a in authors if a],
            "cited_by_count": item.get("is-referenced-by-count"), "is_retracted": False, "retraction_checked": False,
            "abstract": _clean_abstract(item.get("abstract") or "")[:1800], "context": "", "origin": "crossref", "external_ids": {}}


def _strip_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    return doi.replace("https://doi.org/", "").replace("http://doi.org/", "").strip() or None


def _openalex_kind(work: dict) -> str:
    wtype = work.get("type") or ""
    venue_type = ((work.get("primary_location") or {}).get("source") or {}).get("type")
    if wtype == "review":
        return "review"
    if wtype in ("preprint", "posted-content"):
        return "preprint"
    if wtype in ("book", "book-chapter", "monograph"):
        return "book_specialist"
    if wtype == "dataset":
        return "dataset"
    if wtype == "retraction":
        return "retraction"
    if wtype == "article":
        return "peer_review" if venue_type == "journal" else "preprint" if venue_type == "repository" else "conference"
    return "comment" if wtype in ("letter", "editorial", "erratum") else "peer_review"


def work_to_candidate(w: dict) -> dict:
    loc = w.get("primary_location") or {}
    doi = _strip_doi(w.get("doi"))
    return {"candidate_id": "oa:" + str(w.get("id", "")).rsplit("/", 1)[-1], "title": _plain(w.get("display_name")) or "(untitled)",
            "year": w.get("publication_year"), "doi": doi, "url": loc.get("landing_page_url") or (f"https://doi.org/{doi}" if doi else None),
            "venue": _plain((loc.get("source") or {}).get("display_name")), "kind": _openalex_kind(w),
            "authors": [n for n in (((a or {}).get("author") or {}).get("display_name") for a in (w.get("authorships") or [])[:6]) if n],
            "cited_by_count": w.get("cited_by_count"), "is_retracted": bool(w.get("is_retracted")),
            "abstract": rebuild_abstract(w.get("abstract_inverted_index"))[:1800], "context": "", "origin": "openalex",
            "external_ids": {"openalex": w.get("id")}}


OPENLIBRARY = "https://openlibrary.org/search.json"
OL_FIELDS = "key,title,subtitle,author_name,first_publish_year,publisher,first_sentence,isbn,number_of_pages_median"


def book_to_candidate(d: dict) -> dict:
    title = d.get("title") or "(untitled)"
    if d.get("subtitle"):
        title = f"{title}: {d['subtitle']}"
    first = d.get("first_sentence")
    first = first[0] if isinstance(first, list) and first else first if isinstance(first, str) else ""
    return {"candidate_id": "ol:" + str(d.get("key", title))[:120], "title": title[:400], "year": d.get("first_publish_year"),
            "doi": None, "url": f"https://openlibrary.org{d['key']}" if d.get("key") else None,
            "venue": (d.get("publisher") or [None])[0], "kind": "book", "authors": [a for a in (d.get("author_name") or [])[:6] if a],
            "cited_by_count": None, "is_retracted": False, "abstract": str(first)[:600], "context": "", "origin": "openlibrary",
            "external_ids": {"openlibrary": d.get("key"), "isbn": (d.get("isbn") or [None])[0]}}


class Scholarly:
    def __init__(self, settings, http: httpx.Client | None = None):
        self.settings = settings
        self.http = http or httpx.Client(timeout=30, headers={"User-Agent": "Truth-Decoder/0.3"})

    def _get(self, service: str, url: str, params: dict | None = None, headers: dict | None = None, allow_404=False):
        try:
            r = self.http.get(url, params=params or {}, headers=headers or {})
        except httpx.HTTPError as exc:
            raise ScholarlyError(f"Can't reach {service}. Check your internet connection.") from exc
        if r.status_code == 404 and allow_404:
            return None
        if r.status_code == 429:
            raise ScholarlyError(f"{service} is rate-limiting requests. Wait a minute, or add a free API key to backend/.env.")
        if r.status_code in (401, 403):
            raise ScholarlyError(f"{service} refused the request ({r.status_code}). Check its API key in backend/.env.")
        if r.status_code >= 400:
            raise ScholarlyError(f"{service} returned an error ({r.status_code}). Try again shortly.")
        try:
            data = r.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise ScholarlyError(f"{service} sent back a page instead of data. Try again shortly.")
        return data

    # ---- OpenAlex ----
    def _oa(self):
        key = os.environ.get("OPENALEX_API_KEY")
        return {}, ({"Authorization": f"Bearer {key}"} if key else {})

    def openalex_search(self, query: str, per_page: int = 6) -> list[dict]:
        params, headers = self._oa()
        data = self._get("OpenAlex", f"{OPENALEX}/works", params | {"search": query, "per_page": per_page, "select": OA_FIELDS}, headers)
        return [work_to_candidate(w) for w in data.get("results") or [] if w]

    def openalex_by_doi(self, doi: str) -> dict | None:
        params, headers = self._oa()
        data = self._get("OpenAlex", f"{OPENALEX}/works/doi:{_doi_path(doi)}", params | {"select": OA_FIELDS}, headers, allow_404=True)
        return work_to_candidate(data) if data else None

    # ---- Crossref (free, no key; used when OpenAlex searching is unavailable) ----
    def _cr_params(self):
        return {"mailto": self.settings.contact_email} if self.settings.contact_email else {}

    def crossref_search(self, query: str, per_page: int = 6) -> list[dict]:
        data = self._get("Crossref", CROSSREF, self._cr_params() | {"query.bibliographic": query, "rows": per_page, "select": CR_FIELDS})
        return [crossref_to_candidate(i) for i in (data.get("message") or {}).get("items") or [] if i]

    def crossref_retracted(self, doi: str) -> bool:
        """True if Crossref holds a notice that this DOI was retracted, withdrawn or removed."""
        data = self._get("Crossref", CROSSREF, self._cr_params() | {"filter": f"updates:{doi}", "rows": 20}) or {}
        for item in (data.get("message") or {}).get("items") or []:
            for u in item.get("update-to") or []:
                if u.get("type") in ("retraction", "withdrawal", "removal") and str(u.get("DOI", "")).lower() == doi.lower():
                    return True
        return False

    def search(self, query: str, per_page: int = 6) -> dict:
        """Search OpenAlex; if it's unavailable (no key, rate limit, outage), search Crossref instead."""
        try:
            return {"service": "OpenAlex", "candidates": self.openalex_search(query, per_page)}
        except ScholarlyError as first:
            try:
                return {"service": "Crossref", "candidates": self.crossref_search(query, per_page), "fallback_reason": str(first)}
            except ScholarlyError:
                raise first

    # ---- Open Library (books, including independent and self-published research) ----
    def books(self, query: str, limit: int = 5) -> list[dict]:
        data = self._get("Open Library", OPENLIBRARY, {"q": query, "limit": limit, "fields": OL_FIELDS}) or {}
        return [book_to_candidate(d) for d in data.get("docs") or [] if d]

    # ---- Semantic Scholar ----
    def citing_contexts(self, doi: str, limit: int = 40) -> list[dict]:
        key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
        data = self._get("Semantic Scholar", f"{S2}/paper/DOI:{_doi_path(doi)}/citations",
                         {"fields": "title,year,venue,citationCount,externalIds,url,contexts,intents,isInfluential", "limit": limit},
                         {"x-api-key": key} if key else {}, allow_404=True) or {}
        out = []
        for row in data.get("data") or []:
            if not row:
                continue
            contexts = [c for c in row.get("contexts") or [] if c]
            if not contexts:
                continue
            p = row.get("citingPaper") or {}
            cdoi = (p.get("externalIds") or {}).get("DOI")
            out.append({"candidate_id": "s2:" + (cdoi or p.get("title") or "")[:120], "title": p.get("title") or "(untitled)",
                        "year": p.get("year"), "doi": cdoi, "url": p.get("url"), "venue": p.get("venue"), "kind": "peer_review",
                        "authors": [], "cited_by_count": p.get("citationCount"),
                        "is_retracted": False, "retraction_checked": False, "abstract": "",
                        "context": " ... ".join(contexts[:2])[:900], "intents": row.get("intents") or [],
                        "influential": bool(row.get("isInfluential")), "origin": "citation", "external_ids": {"cites_doi": doi}})
        out.sort(key=lambda c: (not c["influential"], -(c["cited_by_count"] or 0)))
        return out

    # ---- Google Fact Check Tools ----
    def factchecks(self, query: str, limit: int = 10) -> list[dict]:
        key = os.environ.get("GOOGLE_FACTCHECK_API_KEY")
        if not key:
            raise ScholarlyError("Searching published fact-checks needs a free Google API key. Add GOOGLE_FACTCHECK_API_KEY to backend/.env.")
        data = self._get("Google Fact Check Tools", FACTCHECK, {"query": query[:300], "languageCode": "en", "pageSize": limit, "key": key}) or {}
        out = []
        for claim in data.get("claims") or []:
            for rev in claim.get("claimReview") or []:
                pub = (rev.get("publisher") or {}).get("name") or (rev.get("publisher") or {}).get("site") or "Fact-checker"
                out.append({"candidate_id": "fc:" + (rev.get("url") or "")[:200], "title": rev.get("title") or f"{pub} review",
                            "year": int(rev["reviewDate"][:4]) if str(rev.get("reviewDate") or "")[:4].isdigit() else None, "doi": None, "url": rev.get("url"),
                            "venue": pub, "kind": "fact_check", "authors": [pub], "cited_by_count": None, "is_retracted": False,
                            "abstract": "", "context": f"Rated {rev.get('textualRating') or 'unrated'}. Claim checked: {claim.get('text') or ''}"[:900],
                            "origin": "factcheck", "external_ids": {"factcheck_url": rev.get("url")}})
        return out
