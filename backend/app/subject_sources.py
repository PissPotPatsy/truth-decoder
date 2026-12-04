"""What the outside world knows about a place or subject, for the subject research page.

Wikipedia (the best article and its summary), Wikidata (key facts, read from QLever's SPARQL mirror when the Wikidata API
refuses), OpenAlex (papers, preprints, books and datasets), Open Library (books), the Internet Archive (older printed texts)
and Zenodo (independent researchers' deposits). Every fetcher takes an httpx client so tests can inject a MockTransport one,
returns plain JSON-ready dicts and lists, and raises site_sources.FetchError naming the service when it can't answer.
No email address is sent anywhere except the optional `email`, which goes to OpenAlex as `mailto` only when given.
"""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from urllib.parse import quote, unquote

import httpx

from app.scholarly import _plain, rebuild_abstract
from app.site_sources import PREFIXES, UA, FetchError, _wkt

TIMEOUT = 25.0
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
QLEVER = "https://qlever.dev/api/wikidata"
OPENALEX_WORKS = "https://api.openalex.org/works"
OPENLIBRARY_SEARCH = "https://openlibrary.org/search.json"
ARCHIVE_SEARCH = "https://archive.org/advancedsearch.php"
ZENODO_RECORDS = "https://zenodo.org/api/records"
OA_SELECT = ("id,doi,display_name,publication_year,type,cited_by_count,is_retracted,abstract_inverted_index,primary_location,"
             "authorships,open_access,best_oa_location")
SPARQL_PREFIXES = PREFIXES + "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
# Wikidata properties shown as key facts, in display order.
FACT_PROPS = {
    "P31": "instance of", "P17": "country", "P131": "located in", "P361": "part of", "P571": "inception",
    "P2348": "time period", "P2596": "culture", "P186": "material", "P170": "creator", "P276": "location",
    "P195": "collection", "P61": "discoverer", "P575": "time of discovery", "P1435": "heritage designation",
    "P973": "described at URL", "P856": "official website",
}
TIME_PROPS = {"P571", "P575"}
ENTITY = "http://www.wikidata.org/entity/"
DIRECT = "http://www.wikidata.org/prop/direct/"
RDF_LABEL, RDF_DESCRIPTION, RDF_ALIAS = ("http://www.w3.org/2000/01/rdf-schema#label", "http://schema.org/description",
                                         "http://www.w3.org/2004/02/skos/core#altLabel")
# Output keys of gather() and the service behind each, for error messages.
SOURCES = {"wikipedia": "Wikipedia", "wikidata": "Wikidata", "papers": "OpenAlex", "books": "Open Library",
           "old_texts": "The Internet Archive", "independent": "Zenodo"}


class _NoItem(FetchError):
    """Wikidata answered, and it has no such item: there's nothing to fall back for."""


# ---------------------------------------------------------------- shared
@contextmanager
def _session(client):
    """The caller's client, or one opened here with the UA header and closed when the work is done."""
    if client is not None:
        yield client
        return
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": UA}, follow_redirects=True) as c:
        yield c


def _short(text, n: int = 200) -> str:
    return (_plain(text) or "")[:n] if isinstance(text, str) else ""


def _why(r: httpx.Response) -> str:
    """A service's own short explanation of an error, when it gives one in text or JSON (not an HTML error page)."""
    ctype = r.headers.get("content-type", "")
    if "html" in ctype:
        return ""
    if "json" in ctype:
        try:
            d = r.json()
        except ValueError:
            return ""
        e = (d.get("message") or d.get("error") or d.get("detail")) if isinstance(d, dict) else None
        if isinstance(e, dict):
            e = e.get("info") or e.get("message")
        return _short(e)
    return _short(r.text)


def _json(r: httpx.Response, service: str, hint: str = "", allow_404: bool = False):
    if allow_404 and r.status_code == 404:
        return None
    if r.status_code >= 400:
        what = "is rate-limiting requests" if r.status_code == 429 else "refused the request"
        why = _why(r)
        raise FetchError(f"{service} {what} (HTTP {r.status_code}){': ' + why if why else ''}." + (f" {hint}" if hint else ""))
    try:
        return r.json()
    except ValueError:
        raise FetchError(f"{service} sent a reply that isn't JSON.") from None


def _get(c, service: str, url: str, params=None, headers=None, hint: str = "", allow_404: bool = False):
    try:
        r = c.get(url, params=params, headers={"User-Agent": UA, **(headers or {})}, timeout=TIMEOUT, follow_redirects=True)
    except httpx.HTTPError as e:
        raise FetchError(f"{service} couldn't be reached: {e or type(e).__name__}") from None
    return _json(r, service, hint, allow_404)


def _terms(query: str) -> str:
    """Plain words for search engines that read Lucene/Solr syntax, so a stray colon or bracket can't break the query."""
    q = re.sub(r'[+!(){}\[\]^"~*?:\\/&|<>=]', " ", query or "")
    q = re.sub(r"(?<!\w)-", " ", q)
    return " ".join(w for w in q.split() if w not in ("AND", "OR", "NOT"))


def _first(v):
    return (v[0] if v else None) if isinstance(v, list) else v


def _year_of(v) -> int | None:
    m = re.search(r"(?<!\d)(\d{4})(?!\d)", str(_first(v) or ""))
    return int(m.group(1)) if m else None


def _unique(values) -> list:
    return list(dict.fromkeys(v for v in values if v not in (None, "")))


# ---------------------------------------------------------------- Wikipedia
def wikipedia(query: str, client=None, lang: str = "en") -> dict | None:
    """The best Wikipedia article for the query (an exact title match if the search finds one, else the top result,
    skipping disambiguation pages when a later result has an article) with its summary; None when nothing matches."""
    query = (query or "").strip()
    if not query:
        return None
    if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})*", lang or ""):
        raise FetchError("Wikipedia's language is given by its code, such as 'en'.")
    base = f"https://{lang}.wikipedia.org"
    with _session(client) as c:
        data = _get(c, "Wikipedia", f"{base}/w/api.php",
                    {"action": "query", "list": "search", "srsearch": query, "srlimit": 5, "format": "json"})
        if data.get("error"):
            raise FetchError(f"Wikipedia refused the search: {_short((data['error'] or {}).get('info'))}")
        titles = _unique(h.get("title") for h in ((data.get("query") or {}).get("search") or []))
        if not titles:
            return None
        exact = next((t for t in titles if t.casefold() == query.casefold()), None)
        order = ([exact] if exact else []) + [t for t in titles if t != exact]
        pick = None
        for title in order[:3]:
            s = _get(c, "Wikipedia", f"{base}/api/rest_v1/page/summary/{quote(title.replace(' ', '_'), safe='')}", allow_404=True)
            if s and (pick is None or s.get("type") != "disambiguation"):
                pick = (title, s)
            if pick and pick[1].get("type") != "disambiguation":
                break
    if pick is None:
        return None
    title, s = pick
    name = (s.get("titles") or {}).get("normalized") or (s.get("title") or title).replace("_", " ")
    coords = s.get("coordinates") or {}
    url = ((s.get("content_urls") or {}).get("desktop") or {}).get("page") or f"{base}/wiki/{quote(name.replace(' ', '_'))}"
    return {"title": name, "description": s.get("description"),
            "extract": (s.get("extract") or _plain(s.get("extract_html")) or "").strip(), "url": url,
            "thumbnail": (s.get("thumbnail") or {}).get("source"),
            "coordinates": {"lat": coords["lat"], "lon": coords["lon"]} if "lat" in coords and "lon" in coords else None,
            "wikidata": s.get("wikibase_item"), "others": [t for t in titles if t != title][:4]}


# ---------------------------------------------------------------- Wikidata
def wikidata_year(value: str, astronomical: bool = False) -> str | None:
    """'-3200-00-00T00:00:00Z' -> '3200 BC', '+0600-00-00T00:00:00Z' -> 'AD 600'.

    The Wikidata API writes years BC as negative historical years (-3200 is 3200 BC), so the year is used as given.
    Its RDF export, which SPARQL mirrors serve, follows XSD 1.1 where year 0 is 1 BC (-3199 is 3200 BC; Julius Caesar's
    death in 44 BC reads -0043 there): pass astronomical=True for those.
    """
    m = re.match(r"^\s*([+-]?)0*(\d+)", value or "")
    if not m:
        return None
    n = int(m.group(2))
    if m.group(1) == "-" or (astronomical and n == 0):
        return f"{n + 1 if astronomical else n} BC"
    return f"AD {n}" if n else None


def _truthy(statements) -> list[dict]:
    """Best-rank statements with a value, as Wikidata's own 'truthy' view has them: preferred ones if any, else normal."""
    kept = [s for s in statements or [] if s.get("rank") != "deprecated"]
    if any(s.get("rank") == "preferred" for s in kept):
        kept = [s for s in kept if s.get("rank") == "preferred"]
    return [s["mainsnak"] for s in kept if (s.get("mainsnak") or {}).get("snaktype") == "value"]


def _sparql(c, query: str) -> list[dict]:
    try:
        r = c.post(QLEVER, data={"query": SPARQL_PREFIXES + query}, timeout=TIMEOUT,
                   headers={"Accept": "application/sparql-results+json", "User-Agent": UA})
    except httpx.HTTPError as e:
        raise FetchError(f"QLever (Wikidata mirror) couldn't be reached: {e or type(e).__name__}") from None
    data = _json(r, "QLever (Wikidata mirror)")
    try:
        return data["results"]["bindings"]
    except (KeyError, TypeError):
        raise FetchError("QLever (Wikidata mirror) sent an unexpected reply.") from None


def _labels(c, ids) -> dict:
    """English labels for entity ids: the Wikidata API, then QLever; ids left unlabelled are shown as they are."""
    ids, out = _unique(ids), {}
    try:
        for i in range(0, len(ids), 50):
            data = _get(c, "The Wikidata API", WIKIDATA_API, {"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]),
                                                             "props": "labels", "languages": "en", "format": "json"})
            for q, e in (data.get("entities") or {}).items():
                label = (((e or {}).get("labels") or {}).get("en") or {}).get("value")
                if label:
                    out[q] = label
    except FetchError:
        missing = [q for q in ids if q not in out]
        try:
            rows = _sparql(c, "SELECT ?x ?l WHERE { VALUES ?x { %s } ?x rdfs:label ?l . FILTER(LANG(?l) = \"en\") }"
                           % " ".join(f"wd:{q}" for q in missing))
            out.update({r["x"]["value"].removeprefix(ENTITY): r["l"]["value"] for r in rows if "x" in r and "l" in r})
        except FetchError:
            pass
    return out


def _facts(values: dict) -> list[dict]:
    return [{"property": name, "pid": pid, "values": _unique(values.get(pid, []))} for pid, name in FACT_PROPS.items()
            if _unique(values.get(pid, []))]


def _wikidata_api(c, qid: str) -> dict:
    data = _get(c, "The Wikidata API", WIKIDATA_API, {"action": "wbgetentities", "ids": qid, "format": "json", "languages": "en",
                                                     "props": "labels|descriptions|aliases|claims|sitelinks"})
    if data.get("error"):
        err = data["error"] or {}
        if err.get("code") == "no-such-entity":
            raise _NoItem(f"Wikidata has no item {qid}.")
        raise FetchError(f"The Wikidata API refused the request: {_short(err.get('info') or err.get('code'))}")
    ent = (data.get("entities") or {}).get(qid) or next(iter((data.get("entities") or {}).values()), None)
    if not ent or "missing" in ent:
        raise _NoItem(f"Wikidata has no item {qid}.")
    claims = ent.get("claims") or {}
    raw, refs = {}, []
    for pid in FACT_PROPS:
        for snak in _truthy(claims.get(pid)):
            dv = snak.get("datavalue") or {}
            v, kind = dv.get("value"), dv.get("type")
            if kind == "wikibase-entityid" and isinstance(v, dict) and v.get("id"):
                raw.setdefault(pid, []).append(("id", v["id"]))
                refs.append(v["id"])
            elif kind == "time" and isinstance(v, dict):
                raw.setdefault(pid, []).append(("text", wikidata_year(v.get("time"))))
            elif kind == "monolingualtext" and isinstance(v, dict):
                raw.setdefault(pid, []).append(("text", v.get("text")))
            elif kind == "quantity" and isinstance(v, dict):
                raw.setdefault(pid, []).append(("text", str(v.get("amount", "")).lstrip("+")))
            elif kind == "string":
                raw.setdefault(pid, []).append(("text", v))
    labels = _labels(c, refs) if refs else {}
    values = {pid: [labels.get(v, v) if k == "id" else v for k, v in vals] for pid, vals in raw.items()}
    coord = next((s["datavalue"]["value"] for s in _truthy(claims.get("P625"))
                  if (s.get("datavalue") or {}).get("type") == "globecoordinate"), None)
    image = next((s["datavalue"]["value"] for s in _truthy(claims.get("P18")) if (s.get("datavalue") or {}).get("type") == "string"), None)
    return {"qid": qid, "label": ((ent.get("labels") or {}).get("en") or {}).get("value"),
            "description": ((ent.get("descriptions") or {}).get("en") or {}).get("value"),
            "aliases": _unique(a.get("value") for a in ((ent.get("aliases") or {}).get("en") or [])),
            "facts": _facts(values),
            "coordinates": {"lat": coord["latitude"], "lon": coord["longitude"]} if coord else None,
            "image": image, "url": f"https://www.wikidata.org/wiki/{qid}", "via": "wikidata"}


def _wikidata_qlever(c, qid: str) -> dict:
    props = " ".join(["rdfs:label", "schema:description", "skos:altLabel", "wdt:P625", "wdt:P18"] + [f"wdt:{p}" for p in FACT_PROPS])
    rows = _sparql(c, f"SELECT ?p ?v ?l WHERE {{ VALUES ?p {{ {props} }} wd:{qid} ?p ?v . "
                      f'FILTER(!isLiteral(?v) || LANG(?v) = "" || LANG(?v) = "en") '
                      f'OPTIONAL {{ ?v rdfs:label ?l . FILTER(LANG(?l) = "en") }} }}')
    if not rows:
        raise _NoItem(f"Wikidata has no item {qid} (QLever's mirror knows nothing about it in English).")
    label = description = coords = image = None
    aliases, values = [], {}
    for b in rows:
        p, v = (b.get("p") or {}).get("value", ""), b.get("v") or {}
        val = v.get("value")
        if v.get("type") == "bnode" or not val or "/.well-known/genid/" in val:  # 'unknown value' statements
            continue
        if p == RDF_LABEL:
            label = label or val
        elif p == RDF_DESCRIPTION:
            description = description or val
        elif p == RDF_ALIAS:
            aliases.append(val)
        elif p == DIRECT + "P625":
            lat, lon = _wkt(val)
            coords = coords or ({"lat": lat, "lon": lon} if lat is not None else None)
        elif p == DIRECT + "P18":
            image = image or unquote(val.rsplit("/", 1)[-1])
        elif p.startswith(DIRECT):
            pid = p.removeprefix(DIRECT)
            if v.get("type") == "uri" and val.startswith(ENTITY):
                val = (b.get("l") or {}).get("value") or val.removeprefix(ENTITY)
            elif pid in TIME_PROPS:
                val = wikidata_year(val, astronomical=True)
            values.setdefault(pid, []).append(val)
    return {"qid": qid, "label": label, "description": description, "aliases": _unique(aliases), "facts": _facts(values),
            "coordinates": coords, "image": image, "url": f"https://www.wikidata.org/wiki/{qid}", "via": "qlever"}


def wikidata_facts(qid: str, client=None) -> dict:
    """Key facts about a Wikidata item, with entity values as English labels. Reads the Wikidata API, and QLever's SPARQL
    mirror when the API fails or rate-limits."""
    qid = (qid or "").strip().upper()
    if not re.fullmatch(r"Q\d+", qid):
        raise FetchError("A Wikidata item is given by its id, such as Q217207.")
    with _session(client) as c:
        try:
            return _wikidata_api(c, qid)
        except _NoItem:
            raise
        except FetchError as api_error:
            try:
                return _wikidata_qlever(c, qid)
            except _NoItem:
                raise
            except FetchError as e:
                raise FetchError(f"Wikidata couldn't be reached. {api_error} {e}") from None


# ---------------------------------------------------------------- OpenAlex
def _work(w: dict, recent: bool) -> dict:
    loc = w.get("primary_location") or {}
    best = w.get("best_oa_location") or {}
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", w.get("doi") or "", flags=re.I) or None
    return {"id": w.get("id"), "title": _plain(w.get("display_name") or "") or "(untitled)", "year": w.get("publication_year"),
            "type": w.get("type"), "venue": _plain((loc.get("source") or {}).get("display_name")), "doi": doi,
            "url": w.get("doi") or loc.get("landing_page_url") or w.get("id"),
            "authors": [a["author"]["display_name"] for a in (w.get("authorships") or []) if (a.get("author") or {}).get("display_name")][:4],
            "cited_by": w.get("cited_by_count") or 0, "is_retracted": bool(w.get("is_retracted")),
            "abstract": (_plain(rebuild_abstract(w.get("abstract_inverted_index"))) or "")[:600],
            "open_access_url": (w.get("open_access") or {}).get("oa_url") or best.get("pdf_url") or best.get("landing_page_url"),
            "recent": recent}


def openalex_works(query: str, client=None, email: str = "", per_page: int = 15) -> list[dict]:
    """Papers, preprints, books and datasets about the subject: the most relevant, plus the newest whose titles name it
    (marked recent). Uses OPENALEX_API_KEY from the environment when set; sends `email` as mailto only when given."""
    query = (query or "").strip()
    if not query:
        return []
    base = {"select": OA_SELECT, **({"mailto": email} if email else {})}
    key = os.environ.get("OPENALEX_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    hint = "" if key else "A free OPENALEX_API_KEY in backend/.env gives this app a budget of its own."
    calls = [(False, {"search": query, "sort": "relevance_score:desc", "per-page": per_page}),
             (True, {"filter": "title.search:" + re.sub(r"[,|]", " ", query), "sort": "publication_date:desc", "per-page": 10})]
    found, errors = {}, []
    with _session(client) as c:
        for recent, params in calls:
            try:
                data = _get(c, "OpenAlex", OPENALEX_WORKS, base | params, headers, hint)
            except FetchError as e:
                errors.append(e)
                continue
            for w in data.get("results") or []:
                wid = w.get("id")
                if not wid:
                    continue
                if wid in found:
                    found[wid]["recent"] = found[wid]["recent"] or recent
                else:
                    found[wid] = _work(w, recent)
    if len(errors) == len(calls):
        raise errors[0]
    return list(found.values())


# ---------------------------------------------------------------- Open Library, Internet Archive, Zenodo
def books(query: str, client=None, limit: int = 10) -> list[dict]:
    """Books about the subject from Open Library; `readable` means the Internet Archive holds a scan to read or borrow."""
    q = _terms(query)
    if not q:
        return []
    with _session(client) as c:
        data = _get(c, "Open Library", OPENLIBRARY_SEARCH,
                    {"q": q, "limit": limit, "fields": "key,title,author_name,first_publish_year,edition_count,cover_i,ia"})
    out = []
    for d in data.get("docs") or []:
        key = d.get("key") or ""
        out.append({"title": _plain(d.get("title") or "") or "(untitled)", "authors": (d.get("author_name") or [])[:4],
                    "year": d.get("first_publish_year"), "editions": d.get("edition_count") or 0,
                    "url": f"https://openlibrary.org{key}" if key.startswith("/") else None,
                    "cover": f"https://covers.openlibrary.org/b/id/{d['cover_i']}-M.jpg" if d.get("cover_i") else None,
                    "readable": bool(d.get("ia"))})
    return out


def old_texts(query: str, client=None, rows: int = 10) -> list[dict]:
    """Texts on the Internet Archive: those with the words in their title first, then any that mention them, each set
    most downloaded first with anything printed before 1960 moved to the front."""
    q = _terms(query)
    if not q:
        return []
    fields = ["identifier", "title", "creator", "year", "date", "downloads"]
    seen, tiers = set(), []
    with _session(client) as c:
        for scope in (f"title:({q}) AND mediatype:texts", f"({q}) AND mediatype:texts"):
            if sum(len(t) for t in tiers) >= rows:
                break
            data = _get(c, "The Internet Archive", ARCHIVE_SEARCH,
                        {"q": scope, "fl[]": fields, "sort[]": "downloads desc", "rows": rows, "output": "json"})
            tier = []
            for d in (data.get("response") or {}).get("docs") or []:
                ident = d.get("identifier")
                if not ident or ident in seen:
                    continue
                seen.add(ident)
                creator = d.get("creator")
                try:
                    downloads = int(float(d.get("downloads") or 0))
                except (TypeError, ValueError):
                    downloads = 0
                tier.append({"title": _plain(str(_first(d.get("title")) or "")) or ident,
                             "creator": "; ".join(map(str, creator)) if isinstance(creator, list) else creator,
                             "year": _year_of(d.get("year")) or _year_of(d.get("date")),
                             "url": f"https://archive.org/details/{ident}", "downloads": downloads})
            tiers.append(sorted(tier, key=lambda x: 0 if x["year"] and x["year"] < 1960 else 1))
    return [x for t in tiers for x in t][:rows]


def zenodo(query: str, client=None, size: int = 10) -> list[dict]:
    """The newest deposits about the subject on Zenodo, where independent researchers publish papers, data and preprints:
    those with every word in the title first, then any that mention every word. Zenodo matches any one word by default,
    and sorted by date that buries the subject."""
    words = _terms(query).split()
    if not words:
        return []
    q = " AND ".join(words)
    out, seen = [], set()
    with _session(client) as c:
        for scope in (f"title:({q})", q):
            if len(out) >= size:
                break
            data = _get(c, "Zenodo", ZENODO_RECORDS, {"q": scope, "size": size, "sort": "mostrecent"})
            for h in (data.get("hits") or {}).get("hits") or []:
                if h.get("id") in seen and h.get("id") is not None:
                    continue
                seen.add(h.get("id"))
                m = h.get("metadata") or {}
                rt = m.get("resource_type") or {}
                links = h.get("links") or {}
                out.append({"title": _plain(m.get("title") or h.get("title") or "") or "(untitled)",
                            "creators": [x["name"] for x in (m.get("creators") or []) if x.get("name")][:4],
                            "date": m.get("publication_date"), "doi": h.get("doi") or m.get("doi"),
                            "url": links.get("self_html") or links.get("html") or (f"https://zenodo.org/records/{h['id']}" if h.get("id") else None),
                            "type": rt.get("title") or rt.get("type"), "description": (_plain(m.get("description") or "") or "")[:400]})
    return out[:size]


# ---------------------------------------------------------------- everything at once
def gather(query: str, qid: str | None = None, email: str = "", client=None) -> dict:
    """Every source for a subject at once. A source that fails is named in `errors` and the rest still come back.
    Wikidata facts are for `qid`, or else the item the Wikipedia article belongs to."""
    query = (query or "").strip()
    if not query:
        raise FetchError("Give a place or subject to research.")
    out = {"query": query, "wikipedia": None, "wikidata": None, "papers": [], "books": [], "old_texts": [], "independent": [],
           "errors": {}}

    def run(key, fn):
        try:
            out[key] = fn()
        except FetchError as e:
            out["errors"][key] = str(e)
        except Exception as e:  # an unexpected reply shouldn't sink the other sources
            out["errors"][key] = f"{SOURCES[key]} sent something unexpected ({type(e).__name__})."

    with _session(client) as c:
        jobs = {"wikipedia": lambda: wikipedia(query, client=c), "papers": lambda: openalex_works(query, client=c, email=email),
                "books": lambda: books(query, client=c), "old_texts": lambda: old_texts(query, client=c),
                "independent": lambda: zenodo(query, client=c)}
        if qid:  # known already, so it needn't wait for Wikipedia
            jobs["wikidata"] = lambda: wikidata_facts(qid, client=c)
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            for f in [pool.submit(run, key, fn) for key, fn in jobs.items()]:
                f.result()
        wid = (out["wikipedia"] or {}).get("wikidata")
        if not qid and wid:
            run("wikidata", lambda: wikidata_facts(wid, client=c))
    return out
