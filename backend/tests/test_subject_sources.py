"""Subject research sources: Wikipedia, Wikidata (with the QLever fallback), OpenAlex, Open Library, the Internet Archive
and Zenodo. Every response comes from an httpx.MockTransport; nothing here touches the network."""
from urllib.parse import parse_qs

import httpx
import pytest

from app import subject_sources as ss
from app.site_sources import UA, FetchError

# ---------------------------------------------------------------- realistic minimal replies
WIKI_SEARCH = {"batchcomplete": "", "query": {"searchinfo": {"totalhits": 412}, "search": [
    {"ns": 0, "title": "Antikythera mechanism", "pageid": 2110, "snippet": "The <span>Antikythera</span> mechanism"},
    {"ns": 0, "title": "Antikythera wreck", "pageid": 2111}, {"ns": 0, "title": "Antikythera", "pageid": 2112},
    {"ns": 0, "title": "Derek J. de Solla Price", "pageid": 2113}, {"ns": 0, "title": "Astronomical clock", "pageid": 2114}]}}


def summary(title, kind="standard", qid="Q100"):
    return {"type": kind, "title": title.replace(" ", "_"), "displaytitle": f"<span>{title}</span>",
            "titles": {"canonical": title.replace(" ", "_"), "normalized": title},
            "description": "Ancient Greek analogue computer", "wikibase_item": qid,
            "extract": f"The {title} is an Ancient Greek hand-powered orrery.", "extract_html": f"<p>The <b>{title}</b> is…</p>",
            "thumbnail": {"source": "https://upload.wikimedia.org/thumb/AM.jpg", "width": 320, "height": 240},
            "coordinates": {"lat": 35.8611, "lon": 23.3075},
            "content_urls": {"desktop": {"page": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"}}}


def item(qid, rank="normal"):
    return {"mainsnak": {"snaktype": "value", "property": "P", "datavalue": {"type": "wikibase-entityid",
                                                                            "value": {"entity-type": "item", "id": qid}}}, "rank": rank}


def time_(t, precision=9):
    return {"mainsnak": {"snaktype": "value", "datavalue": {"type": "time", "value": {
        "time": t, "precision": precision, "calendarmodel": "http://www.wikidata.org/entity/Q1985786"}}}, "rank": "normal"}


def string(v, kind="string"):
    return {"mainsnak": {"snaktype": "value", "datavalue": {"type": kind, "value": v}}, "rank": "normal"}


ENTITY = {"entities": {"Q100": {"type": "item", "id": "Q100",
    "labels": {"en": {"language": "en", "value": "Antikythera mechanism"}},
    "descriptions": {"en": {"language": "en", "value": "ancient analog computer"}},
    "aliases": {"en": [{"language": "en", "value": "Antikythera computer"}]},
    "sitelinks": {"enwiki": {"site": "enwiki", "title": "Antikythera mechanism"}},
    "claims": {
        "P31": [item("Q1"), item("Q2"), item("Q9", rank="deprecated")],
        "P17": [item("Q41")],
        "P571": [time_("-0150-00-00T00:00:00Z")],
        "P575": [time_("+1901-00-00T00:00:00Z")],
        "P186": [item("Q34095")],
        "P195": [item("Q5")],
        "P1435": [item("Q7", rank="preferred"), item("Q8")],
        "P170": [{"mainsnak": {"snaktype": "somevalue"}, "rank": "normal"}],
        "P856": [string("https://example.org/am")],
        "P625": [string({"latitude": 35.86, "longitude": 23.31, "globe": "http://www.wikidata.org/entity/Q2"}, "globecoordinate")],
        "P18": [string("Antikythera mechanism.jpg")]}}}}
LABELS = {"Q1": "analog computer", "Q2": "archaeological artifact", "Q41": "Greece", "Q34095": "bronze",
          "Q5": "National Archaeological Museum, Athens", "Q7": "national treasure", "Q8": "listed object"}


def bind(p, v, label=None):
    """One QLever result row: ?p is a full IRI, ?v a {'type', 'value', ...} binding."""
    row = {"p": {"type": "uri", "value": p}, "v": v}
    if label:
        row["l"] = {"type": "literal", "value": label, "xml:lang": "en"}
    return row


D = "http://www.wikidata.org/prop/direct/"
QLEVER_ROWS = {"head": {"vars": ["p", "v", "l"]}, "results": {"bindings": [
    bind("http://www.w3.org/2000/01/rdf-schema#label", {"type": "literal", "value": "Test Stone", "xml:lang": "en"}),
    bind("http://schema.org/description", {"type": "literal", "value": "menhir in Brittany", "xml:lang": "en"}),
    bind("http://www.w3.org/2004/02/skos/core#altLabel", {"type": "literal", "value": "Men Test", "xml:lang": "en"}),
    bind(D + "P31", {"type": "uri", "value": "http://www.wikidata.org/entity/Q1"}, "megalith"),
    bind(D + "P31", {"type": "uri", "value": "http://www.wikidata.org/entity/Q3"}, "menhir"),
    bind(D + "P17", {"type": "uri", "value": "http://www.wikidata.org/entity/Q142"}),  # no English label: the id is shown
    bind(D + "P571", {"type": "literal", "value": "-3199-01-01T00:00:00Z", "datatype": "http://www.w3.org/2001/XMLSchema#dateTime"}),
    bind(D + "P170", {"type": "uri", "value": "http://www.wikidata.org/.well-known/genid/abc"}),  # unknown value
    bind(D + "P973", {"type": "uri", "value": "https://example.org/stone"}),
    bind(D + "P625", {"type": "literal", "value": "Point(-3.1 47.5)", "datatype": "http://www.opengis.net/ont/geosparql#wktLiteral"}),
    bind(D + "P18", {"type": "uri", "value": "http://commons.wikimedia.org/wiki/Special:FilePath/Test%20stone.jpg"})]}}


def work(n, title, year=2020, authors=6):
    return {"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1000/w{n}", "display_name": title,
            "publication_year": year, "type": "article", "cited_by_count": 40 + n, "is_retracted": n == 2,
            "abstract_inverted_index": {"Gears": [0], "of": [1], "bronze": [2], "x" * 700: [3]},
            "primary_location": {"landing_page_url": f"https://journal.example/w{n}", "source": {"display_name": "Nature &amp; Science"}},
            "authorships": [{"author": {"display_name": f"Author {i}"}} for i in range(authors)],
            "open_access": {"is_oa": True, "oa_url": f"https://oa.example/w{n}.pdf"}, "best_oa_location": None}


OPENALEX_RELEVANT = {"meta": {"count": 2}, "results": [work(1, "Decoding the <i>Antikythera</i> mechanism", 2006),
                                                     work(2, "A model of the cosmos", 2021)]}
OPENALEX_RECENT = {"meta": {"count": 2}, "results": [work(3, "Antikythera mechanism: a new gear count", 2026), work(2, "A model of the cosmos", 2021)]}
OPEN_LIBRARY = {"numFound": 2, "docs": [
    {"key": "/works/OL1W", "title": "Decoding the Heavens", "author_name": ["Jo Marchant"], "first_publish_year": 2008,
     "edition_count": 9, "cover_i": 123, "ia": ["decodingheavens00marc"]},
    {"key": "/works/OL2W", "title": "Gears from the Greeks", "author_name": ["Derek de Solla Price"], "first_publish_year": 1974,
     "edition_count": 3}]}
ARCHIVE = {"responseHeader": {"status": 0}, "response": {"numFound": 4, "start": 0, "docs": [
    {"identifier": "newbook2005", "title": "Modern survey", "creator": "A. Writer", "year": "2005", "downloads": 9000},
    {"identifier": "rhodes1902", "title": "The bronze find off Antikythera", "creator": ["Svoronos, J.", "Rediadis, P."],
     "year": "1902", "downloads": "1200"},
    {"identifier": "undated", "title": "Notes", "downloads": 800},
    {"identifier": "oldreport", "title": ["Report of the Hellenic Society"], "date": "1880-01-01T00:00:00Z", "downloads": 300}]}}
ZENODO = {"hits": {"total": 2, "hits": [
    {"id": 101, "doi": "10.5281/zenodo.101", "links": {"self_html": "https://zenodo.org/records/101"},
     "metadata": {"title": "Gear-tooth counts &amp; CT scans", "publication_date": "2026-05-01",
                  "creators": [{"name": f"Researcher {i}"} for i in range(6)],
                  "resource_type": {"title": "Dataset", "type": "dataset"},
                  "description": "<p>Counts of <b>gear teeth</b> &amp; more.</p>" + "<p>" + "y" * 500 + "</p>"}},
    {"id": 102, "metadata": {"title": "A preprint", "publication_date": "2025-01-01", "resource_type": {"type": "publication"}}}]}}


def world(log=None, fail=(), wikidata_status=200):
    """A MockTransport handler answering for every service; hosts in `fail` answer HTTP 500, 'zenodo.org' can't be reached."""
    def handler(req: httpx.Request):
        if log is not None:
            log.append(req)
        host, path, q = req.url.host, req.url.path, dict(req.url.params)
        if host in fail:
            if host == "zenodo.org":
                raise httpx.ConnectError("connection refused", request=req)
            return httpx.Response(500, text="Internal error")
        if host == "en.wikipedia.org" and path == "/w/api.php":
            return httpx.Response(200, json=WIKI_SEARCH)
        if host == "en.wikipedia.org" and path.startswith("/api/rest_v1/page/summary/"):
            return httpx.Response(200, json=summary(path.rsplit("/", 1)[-1].replace("_", " ")))
        if host == "www.wikidata.org":
            if wikidata_status != 200:
                return httpx.Response(wikidata_status, json={"error": {"code": "too-many", "info": "Too many requests"}})
            if "claims" in q.get("props", ""):
                return httpx.Response(200, json=ENTITY)
            ids = q["ids"].split("|")
            return httpx.Response(200, json={"entities": {i: {"id": i, "labels": {"en": {"value": LABELS[i]}}} for i in ids if i in LABELS}})
        if host == "qlever.dev":
            return httpx.Response(200, json=QLEVER_ROWS)
        if host == "api.openalex.org":
            return httpx.Response(200, json=OPENALEX_RECENT if "filter" in q else OPENALEX_RELEVANT)
        if host == "openlibrary.org":
            return httpx.Response(200, json=OPEN_LIBRARY)
        if host == "archive.org":
            return httpx.Response(200, json=ARCHIVE)
        if host == "zenodo.org":
            return httpx.Response(200, json=ZENODO)
        return httpx.Response(404)
    return handler


def mock(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def _no_openalex_key(monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)


# ---------------------------------------------------------------- Wikipedia
def test_wikipedia_takes_the_top_result_and_its_summary():
    log = []
    w = ss.wikipedia("Antikythera gears", client=mock(world(log)))
    assert w["title"] == "Antikythera mechanism" and w["wikidata"] == "Q100"
    assert w["extract"].startswith("The Antikythera mechanism is") and w["description"] == "Ancient Greek analogue computer"
    assert w["url"] == "https://en.wikipedia.org/wiki/Antikythera_mechanism"
    assert w["thumbnail"].startswith("https://upload.wikimedia.org/") and w["coordinates"] == {"lat": 35.8611, "lon": 23.3075}
    assert w["others"] == ["Antikythera wreck", "Antikythera", "Derek J. de Solla Price", "Astronomical clock"]
    search = log[0].url.params
    assert search["list"] == "search" and search["srsearch"] == "Antikythera gears" and search["srlimit"] == "5"
    assert log[1].url.path == "/api/rest_v1/page/summary/Antikythera_mechanism"
    assert all(r.headers["User-Agent"] == UA for r in log)


def test_wikipedia_prefers_an_exact_title_and_skips_disambiguation():
    exact = ss.wikipedia("antikythera", client=mock(world()))
    assert exact["title"] == "Antikythera" and "Antikythera" not in exact["others"] and len(exact["others"]) == 4

    def handler(req):
        if req.url.path == "/w/api.php":
            return httpx.Response(200, json={"query": {"search": [{"title": "Mercury"}, {"title": "Mercury (planet)"}]}})
        title = req.url.path.rsplit("/", 1)[-1].replace("_", " ")
        return httpx.Response(200, json=summary(title, "disambiguation" if title == "Mercury" else "standard"))
    assert ss.wikipedia("Mercury", client=mock(handler))["title"] == "Mercury (planet)"


def test_wikipedia_returns_none_when_nothing_matches_and_errors_name_the_service():
    empty = mock(lambda req: httpx.Response(200, json={"batchcomplete": "", "query": {"searchinfo": {"totalhits": 0}, "search": []}}))
    assert ss.wikipedia("qwxzy plorb", client=empty) is None
    blocked = mock(lambda req: httpx.Response(403, text="Please respect our robot policy", headers={"content-type": "text/plain"}))
    with pytest.raises(FetchError, match=r"Wikipedia refused the request \(HTTP 403\): Please respect"):
        ss.wikipedia("Stonehenge", client=blocked)
    with pytest.raises(FetchError):
        ss.wikipedia("Stonehenge", client=empty, lang="en.evil.com/")


# ---------------------------------------------------------------- Wikidata
def test_wikidata_facts_from_the_api_with_labels_resolved():
    log = []
    f = ss.wikidata_facts("Q100", client=mock(world(log)))
    assert f["label"] == "Antikythera mechanism" and f["description"] == "ancient analog computer"
    assert f["aliases"] == ["Antikythera computer"] and f["via"] == "wikidata"
    facts = {x["property"]: x["values"] for x in f["facts"]}
    assert facts["instance of"] == ["analog computer", "archaeological artifact"]  # the deprecated claim is left out
    assert facts["country"] == ["Greece"] and facts["material"] == ["bronze"]
    assert facts["inception"] == ["150 BC"] and facts["time of discovery"] == ["AD 1901"]
    assert facts["collection"] == ["National Archaeological Museum, Athens"]
    assert facts["heritage designation"] == ["national treasure"]  # preferred rank wins over normal
    assert facts["official website"] == ["https://example.org/am"] and "creator" not in facts  # 'unknown value' skipped
    assert [x["property"] for x in f["facts"]][:2] == ["instance of", "country"]
    assert f["coordinates"] == {"lat": 35.86, "lon": 23.31} and f["image"] == "Antikythera mechanism.jpg"
    assert f["url"] == "https://www.wikidata.org/wiki/Q100"
    assert len(log) == 2 and log[0].url.params["ids"] == "Q100" and log[0].url.params["props"] == "labels|descriptions|aliases|claims|sitelinks"
    assert set(log[1].url.params["ids"].split("|")) == {"Q1", "Q2", "Q41", "Q34095", "Q5", "Q7"}


@pytest.mark.parametrize("status", [429, 403])
def test_wikidata_falls_back_to_qlever_when_the_api_refuses(status):
    log = []
    f = ss.wikidata_facts("q100", client=mock(world(log, wikidata_status=status)))
    assert [r.url.host for r in log] == ["www.wikidata.org", "qlever.dev"]
    sparql = log[1]
    form = parse_qs(sparql.content.decode())
    assert sparql.method == "POST" and sparql.headers["Accept"] == "application/sparql-results+json"
    assert "PREFIX wd: <http://www.wikidata.org/entity/>" in form["query"][0] and "wd:Q100 ?p ?v" in form["query"][0]
    assert f["via"] == "qlever" and f["label"] == "Test Stone" and f["description"] == "menhir in Brittany" and f["aliases"] == ["Men Test"]
    facts = {x["property"]: x["values"] for x in f["facts"]}
    assert facts["instance of"] == ["megalith", "menhir"] and facts["country"] == ["Q142"]
    assert facts["inception"] == ["3200 BC"]  # SPARQL serves astronomical years: -3199 is 3200 BC
    assert facts["described at URL"] == ["https://example.org/stone"] and "creator" not in facts
    assert f["coordinates"] == {"lat": 47.5, "lon": -3.1} and f["image"] == "Test stone.jpg"


def test_wikidata_reports_both_failures_and_rejects_bad_ids():
    def handler(req):
        return httpx.Response(429, text="slow down", headers={"content-type": "text/plain"})
    with pytest.raises(FetchError, match=r"Wikidata API is rate-limiting.*QLever.*rate-limiting"):
        ss.wikidata_facts("Q100", client=mock(handler))
    calls = []
    with pytest.raises(FetchError, match="such as Q217207"):
        ss.wikidata_facts("Q1 OR 1=1", client=mock(lambda req: calls.append(req) or httpx.Response(200)))
    assert calls == []
    missing = mock(lambda req: httpx.Response(200, json={"error": {"code": "no-such-entity", "info": "Could not find an entity"}}))
    with pytest.raises(FetchError, match="no item Q999999999"):
        ss.wikidata_facts("Q999999999", client=missing)


@pytest.mark.parametrize("value, astronomical, expected", [
    ("-3200-00-00T00:00:00Z", False, "3200 BC"),   # the Wikidata API: historical years, used as given
    ("-3199-00-00T00:00:00Z", False, "3199 BC"),
    ("-0044-03-15T00:00:00Z", False, "44 BC"),
    ("+0600-00-00T00:00:00Z", False, "AD 600"),
    ("+1901-00-00T00:00:00Z", False, "AD 1901"),
    ("-3199-01-01T00:00:00Z", True, "3200 BC"),    # SPARQL (XSD 1.1): year 0 is 1 BC
    ("-0043-03-13T00:00:00Z", True, "44 BC"),
    ("0000-01-01T00:00:00Z", True, "1 BC"),
    ("0600-01-01T00:00:00Z", True, "AD 600"),
    ("", False, None),
])
def test_year_formatting_bc_and_ad(value, astronomical, expected):
    assert ss.wikidata_year(value, astronomical=astronomical) == expected


# ---------------------------------------------------------------- OpenAlex
def test_openalex_merges_relevant_and_newest_work():
    log = []
    works = ss.openalex_works("Antikythera mechanism", client=mock(world(log)))
    assert [w["title"] for w in works] == ["Decoding the Antikythera mechanism", "A model of the cosmos",
                                          "Antikythera mechanism: a new gear count"]
    assert [w["recent"] for w in works] == [False, True, True]
    w = works[0]
    assert w["doi"] == "10.1000/w1" and w["url"] == "https://doi.org/10.1000/w1" and w["year"] == 2006
    assert w["venue"] == "Nature & Science" and w["authors"] == ["Author 0", "Author 1", "Author 2", "Author 3"]
    assert w["abstract"].startswith("Gears of bronze x") and len(w["abstract"]) == 600
    assert w["cited_by"] == 41 and w["is_retracted"] is False and works[1]["is_retracted"] is True
    assert w["open_access_url"] == "https://oa.example/w1.pdf" and w["type"] == "article"
    relevant, recent = (r.url.params for r in log)
    assert relevant["search"] == "Antikythera mechanism" and relevant["sort"] == "relevance_score:desc" and relevant["per-page"] == "15"
    assert recent["filter"] == "title.search:Antikythera mechanism" and recent["sort"] == "publication_date:desc"
    assert recent["per-page"] == "10" and "mailto" not in relevant and "mailto" not in recent


def test_openalex_keeps_what_it_has_when_one_call_fails():
    def handler(req):
        if "filter" in req.url.params:
            return httpx.Response(429, json={"error": "Rate limit exceeded", "message": "Insufficient budget."})
        return httpx.Response(200, json=OPENALEX_RELEVANT)
    assert len(ss.openalex_works("x", client=mock(handler))) == 2
    with pytest.raises(FetchError, match=r"OpenAlex is rate-limiting requests \(HTTP 429\): Insufficient budget.*OPENALEX_API_KEY"):
        ss.openalex_works("x", client=mock(lambda req: httpx.Response(429, json={"message": "Insufficient budget."})))


# ---------------------------------------------------------------- Open Library, Internet Archive, Zenodo
def test_books_from_open_library():
    log = []
    out = ss.books("Antikythera mechanism", client=mock(world(log)), limit=5)
    assert out[0] == {"title": "Decoding the Heavens", "authors": ["Jo Marchant"], "year": 2008, "editions": 9,
                      "url": "https://openlibrary.org/works/OL1W", "cover": "https://covers.openlibrary.org/b/id/123-M.jpg",
                      "readable": True}
    assert out[1]["cover"] is None and out[1]["readable"] is False
    p = log[0].url.params
    assert p["q"] == "Antikythera mechanism" and p["limit"] == "5" and "first_publish_year" in p["fields"]


def test_old_texts_put_older_printed_sources_first():
    log = []
    out = ss.old_texts("Antikythera (mechanism):", client=mock(world(log)))
    assert [x["year"] for x in out] == [1902, 1880, 2005, None]
    assert out[0] == {"title": "The bronze find off Antikythera", "creator": "Svoronos, J.; Rediadis, P.", "year": 1902,
                      "url": "https://archive.org/details/rhodes1902", "downloads": 1200}
    assert out[1]["title"] == "Report of the Hellenic Society"
    p = log[0].url.params  # words in the title first, then anywhere, without repeating a text
    assert p["q"] == "title:(Antikythera mechanism) AND mediatype:texts" and p["sort[]"] == "downloads desc" and p["output"] == "json"
    assert log[1].url.params["q"] == "(Antikythera mechanism) AND mediatype:texts" and len(out) == 4
    assert p.get_list("fl[]") == ["identifier", "title", "creator", "year", "date", "downloads"] and p["rows"] == "10"


def test_zenodo_deposits():
    log = []
    out = ss.zenodo("Antikythera mechanism", client=mock(world(log)), size=5)
    z = out[0]
    assert z["title"] == "Gear-tooth counts & CT scans" and z["creators"] == [f"Researcher {i}" for i in range(4)]
    assert z["date"] == "2026-05-01" and z["doi"] == "10.5281/zenodo.101" and z["url"] == "https://zenodo.org/records/101"
    assert z["type"] == "Dataset" and z["description"].startswith("Counts of gear teeth & more.") and len(z["description"]) == 400
    assert out[1]["type"] == "publication" and out[1]["url"] == "https://zenodo.org/records/102" and out[1]["doi"] is None
    assert dict(log[0].url.params) == {"q": "title:(Antikythera AND mechanism)", "size": "5", "sort": "mostrecent"}  # title first
    assert dict(log[1].url.params)["q"] == "Antikythera AND mechanism" and len(out) == 2  # then anywhere; no repeats
    ss.zenodo('Göbekli Tepe OR "site:" -x', client=mock(world(log)))
    assert log[-1].url.params["q"] == "Göbekli AND Tepe AND site AND x"  # query syntax can't leak in


# ---------------------------------------------------------------- gather
def test_gather_collects_partial_failures_into_errors():
    out = ss.gather("Antikythera mechanism", client=mock(world(fail={"api.openalex.org", "zenodo.org"})))
    assert set(out["errors"]) == {"papers", "independent"}
    assert "OpenAlex" in out["errors"]["papers"] and "HTTP 500" in out["errors"]["papers"]
    assert "Zenodo couldn't be reached" in out["errors"]["independent"]
    assert out["papers"] == [] and out["independent"] == []
    assert out["wikipedia"]["title"] == "Antikythera mechanism" and out["wikidata"]["qid"] == "Q100"  # from the article
    assert len(out["books"]) == 2 and len(out["old_texts"]) == 4 and out["query"] == "Antikythera mechanism"


def test_gather_survives_every_source_failing_and_uses_a_given_qid():
    every = {"en.wikipedia.org", "www.wikidata.org", "qlever.dev", "api.openalex.org", "openlibrary.org", "archive.org", "zenodo.org"}
    out = ss.gather("Stonehenge", qid="Q39671", client=mock(world(fail=every)))
    assert set(out["errors"]) == set(ss.SOURCES) and out["wikipedia"] is None and out["wikidata"] is None
    log = []
    ss.gather("Stonehenge", qid="Q100", client=mock(world(log, fail={"en.wikipedia.org"})))
    assert any(r.url.host == "www.wikidata.org" and r.url.params.get("ids") == "Q100" for r in log)
    with pytest.raises(FetchError):
        ss.gather("   ")


def test_gather_opens_and_closes_its_own_client(monkeypatch):
    made, real = [], httpx.Client

    def factory(**kw):
        made.append(real(transport=httpx.MockTransport(world()), **kw))
        return made[-1]
    monkeypatch.setattr(httpx, "Client", factory)
    out = ss.gather("Antikythera mechanism")
    assert out["errors"] == {} and len(made) == 1 and made[0].is_closed and made[0].headers["User-Agent"] == UA


def everything_sent(req: httpx.Request) -> str:
    return " ".join([str(req.url), req.content.decode(errors="replace"), *(f"{k}: {v}" for k, v in req.headers.items())])


def test_no_email_is_sent_unless_given_and_then_only_to_openalex():
    log = []
    ss.gather("Antikythera mechanism", client=mock(world(log, wikidata_status=429)))
    hosts = {r.url.host for r in log}
    assert {"en.wikipedia.org", "www.wikidata.org", "qlever.dev", "api.openalex.org", "openlibrary.org", "archive.org", "zenodo.org"} <= hosts
    assert not any("@" in everything_sent(r) or "%40" in everything_sent(r) for r in log)
    assert all(r.headers["User-Agent"] == UA for r in log)

    log.clear()
    ss.gather("Antikythera mechanism", email="me@example.org", client=mock(world(log, wikidata_status=429)))
    with_email = [r for r in log if "me@example.org" in everything_sent(r) or "me%40example.org" in everything_sent(r)]
    assert with_email and all(r.url.host == "api.openalex.org" and r.url.params["mailto"] == "me@example.org" for r in with_email)
    assert len(with_email) == len([r for r in log if r.url.host == "api.openalex.org"])
