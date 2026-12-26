"""The library: how its file is built from the research, what the shipped file holds, and the pages' data."""
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.sites import fold
from scripts import build_library as builder

NO_FIXES = {"same_person": {}, "record_only_titles": [], "index_only_files": [], "no_public_abstract": [], "own_journals": {}, "people_text": {"role": [], "views": [], "relation": []},
            "reply_text": [], "claim_text": [], "note_text": [], "same_work": [], "links": {}, "dead_links": [], "add": {"works": []}, "edits": {}}


def work(title="A paper", **kw):
    return {"title": title, "authors": ["Ann Lee"], "year": 2001, "kind": "paper", "venue": "A Journal", "doi": None, "url": "https://example.org/a", "review": "peer_reviewed",
            "status": "ok", "status_note": "", "claim": "It argues something.", "evidence": "New dates.", "evidence_type": "measurement", "side": "alternative",
            "app_claims": [], "places": [], "verified": True} | kw


def person(name="Ann Lee", **kw):
    return {"name": name, "role": "Author", "views": "Holds a view.", "relation": "Wrote with Bo.", "source_url": "https://example.org/p"} | kw


def make(tmp_path, fixes=None, **files):
    folder = tmp_path / "research"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    for name, d in files.items():
        (folder / f"{name}.json").write_text(json.dumps({"topic": name, "people": [], "works": [], "claims": [], "gaps": []} | d), encoding="utf-8")
    return builder.build(folder, json.loads(json.dumps(NO_FIXES | (fixes or {}))))


# ---------------------------------------------------------------- building

def test_same_research_gives_the_same_bytes(tmp_path):
    files = {"a": {"works": [work(places=["Giza", "Baalbek"]), work("Other", doi="10.1234/x")], "people": [person(), person("Bo Ek")]},
             "b": {"works": [work(places=["Aswan"])], "claims": [{"text": "It is so.", "proponents": ["Ann Lee"], "works": ["A paper"], "best_reply": None, "answer_to_reply": None, "already_in_app": None}]}}
    first = builder.dump(make(tmp_path, **files))
    assert builder.dump(make(tmp_path, **dict(reversed(files.items())))) == first
    data = json.loads(first)
    assert data["claims"][0]["works"] == [next(w["id"] for w in data["works"] if w["title"] == "A paper")]
    assert next(w for w in data["works"] if w["title"] == "A paper")["places"] == ["Aswan", "Baalbek", "Giza"]


def test_the_same_work_from_two_files_becomes_one_and_keeps_the_careful_status(tmp_path):
    works = make(tmp_path, a={"works": [work("Über die Sphinx", doi="10.1234/S")]},
                 b={"works": [work("RETRACTED: Uber die Sphinx", doi="10.1234/s", status="retracted", status_note="Retracted in 2024. The authors disagree.", app_claims=["CLM-SPHINX-001"])]})["works"]
    assert len(works) == 1
    w = works[0]
    assert (w["title"], w["status"], w["app_claims"]) == ("Über die Sphinx", "retracted", ["CLM-SPHINX-001"])
    assert "authors disagree" in w["note"]


def test_one_doi_for_a_whole_comments_section_keeps_its_papers_apart(tmp_path):
    works = make(tmp_path, a={"works": [work("More than a vulture: a response", doi="10.1234/s"), work("Critical evaluation of the paper by Lee and others", doi="10.1234/s", authors=["Bo Ek"])]})["works"]
    assert len(works) == 2 and len({w["id"] for w in works}) == 2


@pytest.mark.parametrize("kw,basis", [
    ({"status_note": "Abstract read only."}, "read"),
    ({"status_note": "Checked: Crossref record and abstract; full text not opened."}, "read"),
    ({"status_note": ""}, "read"),
    ({"status_note": "Record confirmed; the full text was not opened, so this summary rests on general knowledge of the work."}, "record"),
    ({"status_note": "Summary written from the title and general knowledge; I did not read the abstract or full text."}, "record"),
    ({"status_note": "", "evidence": "Record confirmed; no abstract was available there, so the full text was not read."}, "record"),
    ({"status_note": "", "verified": False}, "record"),
    ({"status_note": "", "kind": "video"}, "record"),
    ({"status_note": "Transcript read in part.", "kind": "podcast"}, "read"),
    ({"status_note": "Publisher page opened.", "kind": "book"}, "record"),
    ({"status_note": "", "doi": "10.1234/none"}, "record"),
])
def test_only_what_was_read_counts_as_read(tmp_path, kw, basis):
    w = make(tmp_path, {"no_public_abstract": ["10.1234/none"]}, a={"works": [work(**kw)]})["works"][0]
    assert w["basis"] == basis
    assert ("evidence" in w) == (basis == "read")


def test_names_join_only_when_they_agree(tmp_path):
    d = make(tmp_path, {"same_person": {"C. Moore the elder": "Christopher R. Moore"}},
             a={"people": [person("Christopher R. Moore"), person("Andrew M. T. Moore"), person("Allen West")],
                "works": [work("One", authors=["C. R. Moore", "West, Allen"]), work("Two", authors=["Charles Moore"]), work("Three", authors=["Moore"])]},
             b={"people": [person("C. Moore the elder", views="Another view.")]})
    assert [p["name"] for p in d["people"]] == ["Andrew M. T. Moore", "Christopher R. Moore", "Allen West"]
    assert {w["title"]: w.get("people") for w in d["works"]} == {"One": ["allen-west", "christopher-r-moore"], "Two": None, "Three": None}
    assert len(d["people"][1]["views"]) == 2


def test_an_entry_marked_not_to_be_used_is_left_out(tmp_path):
    d = make(tmp_path, {"edits": {"a|works|Force figures": "drop", "a|works|A paper": {"claim": "Reworded."}}}, a={"works": [work("Force figures"), work()]})
    assert [(w["title"], w["claim"]) for w in d["works"]] == [("A paper", "Reworded.")]


def test_a_dead_link_is_replaced_or_said_to_be_dead(tmp_path):
    works = make(tmp_path, {"links": {"https://example.org/old": "https://example.org/new"}, "dead_links": ["https://example.org/gone"]},
                 a={"works": [work("Moved", url="https://example.org/old"), work("Gone", url="https://example.org/gone")]})["works"]
    assert {w["title"]: (w["url"], w.get("link_dead")) for w in works} == {"Gone": ("https://example.org/gone", True), "Moved": ("https://example.org/new", None)}


def test_a_claim_also_lists_the_works_its_reply_and_answer_rest_on(tmp_path):
    claim = {"text": "It is so.", "proponents": ["Ann Lee"], "works": ["Case"], "already_in_app": None,
             "best_reply": {"text": "It isn't.", "url": "https://doi.org/10.1234/Reply"}, "answer_to_reply": {"text": "It is.", "url": "http://www.example.org/answer/"}}
    d = make(tmp_path, a={"claims": [claim], "works": [work("Case"), work("Reply", doi="10.1234/reply", url="https://example.org/r"), work("Answer", url="https://example.org/answer"), work("Other")]})
    titles = {w["id"]: w["title"] for w in d["works"]}
    assert [titles[i] for i in d["claims"][0]["works"]] == ["Case", "Reply", "Answer"]
    shared = make(tmp_path, a={"claims": [claim], "works": [work("Case"), work("Answer", url="https://example.org/answer"), work("Second", url="https://example.org/answer")]})
    assert len(shared["claims"][0]["works"]) == 1  # a page that lists several works names none of them


# ---------------------------------------------------------------- the shipped file

@pytest.fixture(scope="module")
def shipped():
    return json.loads(builder.OUT.read_text(encoding="utf-8"))


def test_every_entry_has_what_the_pages_need(shipped, gold):
    known = {c["claim_id"] for c in gold["claims"]}
    ids = {k: {x["id"] for x in shipped[k]} for k in ("people", "works", "claims")}
    for k in ids:
        assert len(ids[k]) == len(shipped[k]) > 200
    for w in shipped["works"]:
        assert w["title"] and w["side"] in builder.SIDES and w["kind"] in builder.KINDS and w["status"] in builder.STATUSES and w["review"] in builder.REVIEWS, w
        assert w["basis"] in ("read", "record") and isinstance(w["confirmed"], bool) and "authors" in w and "year" in w
        assert re.match(r"https?://\S+$", w["url"]) and (not w.get("doi") or re.match(r"10\.\d{4,9}/\S+$", w["doi"])), w
        assert (w["basis"] == "read") == ("evidence_type" in w), w["title"]
        assert w.get("evidence_type", "argument") in builder.EVIDENCE_TYPES
        assert "evidence" not in w or w["basis"] == "read"
        assert set(w.get("people", [])) <= ids["people"] and set(w.get("app_claims", [])) <= known
    for c in shipped["claims"]:
        assert c["text"] and set(c.get("works", [])) <= ids["works"] and c.get("app_claim", "CLM-SPHINX-001") in known
        assert {p["person"] for p in c["proponents"] if "person" in p} <= ids["people"]
        assert all(re.match(r"https?://", r["url"]) for r in (c.get("reply"), c.get("answer")) if r and "url" in r)


def test_no_work_is_in_twice(shipped):
    dois = Counter((w["doi"].lower(), fold(w["title"])) for w in shipped["works"] if w.get("doi"))
    assert max(dois.values()) == 1
    plain = Counter((fold(w["title"]), w["year"], fold(w["authors"][0]) if w["authors"] else "", w["kind"]) for w in shipped["works"] if not w.get("doi"))
    assert [k for k, n in plain.items() if n > 1] == []


def test_the_wording_belittles_nobody(shipped):
    """Titles keep their authors' words; ours stay neutral, about either side."""
    bad = re.compile(r"debunk|pseudo(?!nym)|crank|crackpot|\bfringe|so-called|nonsense|quack|bogus|discredit|absurd|ridicul|\bwoo\b|conspirac|baseless|unfounded|silly|delusion|gullible|laughable|"
                     r"wacky|purport|supposed|charlatan|grift|fraudster|hostile|\b(lied|liar|lying to)\b|\bI (did|opened|read)\b|lead name|task brief", re.I)
    # "fraud" itself appears where a proponent answers the charge, and "pseudoskepticism" is a proponent's own word.
    ours = [(w["id"], w.get(k, "")) for w in shipped["works"] for k in ("claim", "evidence", "note", "journal_note")]
    ours += [(p["id"], t) for p in shipped["people"] for t in [p.get("role", ""), *p.get("views", []), *p.get("relation", [])] if "pseudoskepticism" not in t]
    ours += [(c["id"], t) for c in shipped["claims"] for t in [c["text"], *(r["text"] for r in (c.get("reply"), c.get("answer")) if r)]]
    assert [(i, t) for i, t in ours if bad.search(t)] == []
    long_quotes = [(i, q) for i, t in ours for q in re.findall(r"[“\"]([^”\"]+)[”\"]", t) if len(q.split()) > 14]
    assert long_quotes == []


def test_a_groups_own_journal_is_named_as_such_on_either_side(shipped):
    noted = {}
    for w in shipped["works"]:
        if w.get("journal_note"):
            noted.setdefault(w["venue"].split(",")[0].split(" 1")[0], w["side"])
    assert all(w.get("journal_note") for w in shipped["works"] if (w.get("venue") or "").startswith("Airbursts and Cratering Impacts"))
    assert any(v.startswith("Skeptic") for v in noted) and any("Geopolymer" in v for v in noted)


def test_retracted_works_stay_and_say_what_the_authors_answered(shipped):
    gone = [w for w in shipped["works"] if w["status"] == "retracted"]
    assert len(gone) >= 6 and all("etract" in w["note"] for w in gone)
    assert sum(bool(re.search(r"disagree|dispute", w["note"])) for w in gone) >= 5


# ---------------------------------------------------------------- the pages' data

@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from app.config import Settings
    from app.main import create_app
    db = tmp_path_factory.mktemp("lib") / "td.db"
    with TestClient(create_app(Settings.from_env({"database_url": f"sqlite:///{db}", "llm_mode": "fake", "sites_seed": "none"}))) as c:
        yield c


def get(client, path="", **params):
    r = client.get(f"/api/library{path}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_it_is_read_on_first_use_not_at_the_start(monkeypatch):
    import subprocess
    import sys
    code = "import app.main, app.library; app.main.create_app(app.main.Settings.from_env({'database_url': 'sqlite://', 'llm_mode': 'fake'})); print(app.library._loaded)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=builder.HERE.parent)
    assert out.stdout.strip() == "None", out.stderr


def test_search_ignores_accents_and_case_and_needs_every_word(client):
    plain, marked = get(client, q="gobekli tepe pillar"), get(client, q="GÖBEKLİ Tepe pillar")
    assert plain["total"] == marked["total"] > 5
    assert plain["items"] == marked["items"]
    assert get(client, q="gobekli zzqx")["total"] == 0
    assert get(client, q="?!")["total"] == 0
    assert get(client, "/people", q="jegues wolkiewiez")["items"][0]["name"] == "Chantal Jègues-Wolkiewiez"
    assert get(client, "/claims", q="gobekli")["total"] >= 5


def test_filters_narrow_and_the_counts_add_up(client):
    everything = get(client)
    assert everything["total"] == sum(everything["facets"]["side"].values()) == sum(everything["facets"]["kind"].values())
    some = get(client, side="alternative", kind="paper", basis="read")
    assert {(w["side"], w["kind"], w["basis"]) for w in some["items"]} == {("alternative", "paper", "read")}
    assert some["total"] == some["facets"]["side"]["alternative"]  # a filter's own list still shows its other choices
    assert set(some["facets"]["side"]) == {"alternative", "mainstream", "neutral"}
    assert all(w["status"] == "retracted" for w in get(client, status="retracted")["items"])
    mine = get(client, person="randall-carlson", limit=200)
    assert mine["total"] > 50 and all("randall-carlson" in [a.get("id") for a in w["authors"]] + [a["id"] for a in w["also_by"]] for w in mine["items"])


def test_paging_covers_everything_once(client):
    ids, offset = [], 0
    while True:
        page = get(client, q="younger dryas", limit=50, offset=offset)
        if not page["items"]:
            break
        ids += [w["id"] for w in page["items"]]
        offset += 50
    assert len(ids) == len(set(ids)) == page["total"] > 100


def test_works_on_a_claim_come_strongest_evidence_first(client):
    got = get(client, claim="CLM-YDIH-001", side="alternative", limit=200)["items"]
    assert all("CLM-YDIH-001" in w["app_claims"] for w in got)
    basis = [w["basis"] for w in got]
    assert basis == sorted(basis) and basis[0] == "read"
    own = get(client, "/claims", q="Azores")["items"][0]
    assert get(client, claim=own["id"])["total"] == own["works"] > 0


def test_a_person_page_has_their_view_their_circle_and_their_claims_with_both_answers(client):
    p = get(client, "/people/randall-carlson")
    assert p["views"] and p["works"] > 50 and p["claims"] and {"id", "name", "works"} == set(p["publishes_with"][0])
    dam = next(c for c in p["claims"] if "ice dam" in c["text"])
    assert dam["reply"]["text"] and dam["answer"]["text"] and dam["reply"]["url"].startswith("http")
    r = client.get("/api/library/people/nobody")
    assert r.status_code == 404 and "library" in r.json()["detail"]


@pytest.mark.parametrize("query", ["side=left", "kind=song", "status=fine", "basis=maybe", "limit=0", "limit=9999", "limit=x", "offset=-1", "offset=99999999999999999999", "q=" + "a" * 201])
def test_odd_input_is_turned_down(client, query):
    assert client.get(f"/api/library?{query}").status_code == 422
    if query.split("=")[0] in ("q", "limit", "offset"):
        assert client.get(f"/api/library/people?{query}").status_code == 422
        assert client.get(f"/api/library/claims?{query}").status_code == 422


@pytest.mark.parametrize("q", ["\x00", "%", "' OR 1=1", "(((", "\u202e", "\U0001f5ff", "a" * 200])
def test_strange_searches_still_answer(client, q):
    assert client.get("/api/library", params={"q": q}).status_code == 200
    assert client.get("/api/search", params={"q": q}).status_code in (200, 422)
    assert client.get("/api/library?q=%ff%fe").status_code == 200  # broken characters


def test_the_search_across_the_app_has_a_library_group(client):
    groups = {g["type"]: g for g in client.get("/api/search", params={"q": "carlson"}).json()["groups"]}
    lib = groups["library"]
    assert lib["label"] == "Library" and lib["total"] > 50
    assert lib["items"][0]["title"] == "Randall Carlson" and lib["items"][0]["route"] == "#/library/person/randall-carlson"
    only = client.get("/api/search", params={"q": "carlson", "groups": "claims"}).json()["groups"]
    assert all(g["type"] == "claims" for g in only)


def test_nothing_in_the_library_reaches_a_verdict(client):
    before = client.get("/api/claims/CLM-YDIH-001").json()
    get(client, claim="CLM-YDIH-001", limit=200)
    client.get("/api/search", params={"q": "younger dryas"})
    assert client.get("/api/claims/CLM-YDIH-001").json() == before
    titles = {w["title"] for w in builder.json.loads(builder.OUT.read_text(encoding="utf-8"))["works"]}
    assert titles
    source = (builder.HERE.parent / "app").rglob("*.py")
    users = {f.name for f in source if re.search(r"\blibrary\.(works|people|claims|person|search|load)\(", f.read_text(encoding="utf-8"))}
    assert users == {"main.py", "search.py"}


def test_no_work_carries_an_unexplained_mark():
    """A mark against a work needs a reason on record. Opinions belong with the claims, where each names its author."""
    works = json.loads((Path(__file__).resolve().parents[1] / "seed" / "library.json").read_text(encoding="utf-8"))["works"]
    assert {w["status"] for w in works} <= {"ok", "corrected", "retracted", "withdrawn"}
    assert [w["title"] for w in works if w["status"] in ("retracted", "withdrawn") and not w.get("note")] == []


def test_an_answer_is_the_proponents_own(shipped):
    """The critics' last word belongs with the reply, for claims of either side."""
    undercut = re.compile(r"rebutted a|does not show|did not rule|critics then|no peer-reviewed test|that do not fit|but not the theory", re.I)
    assert [(c["id"], c["answer"]["text"]) for c in shipped["claims"] if c.get("answer") and undercut.search(c["answer"]["text"])] == []


def test_people_are_described_alike_on_both_sides(shipped):
    judged = re.compile(r"\bdenies\b|unconventional|sympathetic|\bclaims that\b|claimed translator|\bcritic of the impact", re.I)
    assert [(p["id"], t) for p in shipped["people"] for t in [p.get("role", ""), *p.get("views", [])] if judged.search(t)] == []


def test_no_note_says_a_work_was_read_while_its_label_says_not_yet(shipped):
    assert [(w["id"], w["note"]) for w in shipped["works"] if w["basis"] == "record" and re.search(r"\b(checked in|was read|abstract (read|itself)|passages)\b", w.get("note", ""))] == []
