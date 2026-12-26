"""Second round of audit fixes in the service core: what an independent review found."""
import asyncio
import copy
import logging
import os
import subprocess
import sys
import threading
import time

import pytest

from app import anomalies as ledger
from app import main
from app import search as finder
from app.db import backup_database, init_db, make_engine, make_session_factory
from app.models import Anomaly, EvidenceItem, Source, Verdict
from app.seed import seed, sync_gold
from scripts import backup
from tests.test_audit_core import OBS, WRITE, _app, _force, _titles, _wait, own_db  # noqa: F401  (own_db is a fixture)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with _app(tmp_path_factory.mktemp("core2")) as c:
        yield c


def _at_once(*calls):
    """Run the calls together and return what each gave."""
    out, gate = [None] * len(calls), threading.Barrier(len(calls))

    def go(i, fn):
        gate.wait()
        out[i] = fn()
    threads = [threading.Thread(target=go, args=x) for x in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


def _overlaps(monkeypatch, owner, name):
    """Slow a function down and note whether two callers were ever inside it together."""
    real, inside, seen = getattr(owner, name), [], []

    def slow(*a, **k):
        inside.append(1)
        seen.append(len(inside))
        time.sleep(0.1)
        try:
            return real(*a, **k)
        finally:
            inside.pop()
    monkeypatch.setattr(owner, name, slow)
    return seen


# ---------------------------------------------------------------- 1: additions sent together are all kept
def test_additions_to_one_record_sent_together_are_all_kept(client, monkeypatch):
    sid = client.post("/api/sites", json={"name": "Crowded stone", "lat": 3.5, "lon": 4.5}).json()["site_id"]
    seen = _overlaps(monkeypatch, main.gazetteer, "normalise")
    out = _at_once(*[lambda i=i: client.post(f"/api/sites/{sid}/additions", json={"notes": f"note-{i}."}) for i in range(5)])
    assert [r.status_code for r in out] == [200] * 5 and max(seen) == 1
    notes = client.get(f"/api/sites/{sid}").json()["notes"]
    assert [i for i in range(5) if f"note-{i}." in notes] == list(range(5))


def test_notes_on_one_anomaly_sent_together_are_all_kept(client, monkeypatch):
    aid = client.post("/api/anomalies", json=OBS | {"title": "Crowded anomaly"}).json()["anomaly_id"]
    seen = _overlaps(monkeypatch, ledger, "check_links")
    out = _at_once(*[lambda i=i: client.patch(f"/api/anomalies/{aid}", json={"note": f"note {i}"}) for i in range(5)])
    assert [r.status_code for r in out] == [200] * 5 and max(seen) == 1
    assert {h["note"] for h in client.get(f"/api/anomalies/{aid}").json()["history"]} >= {f"note {i}" for i in range(5)}


def test_anomalies_logged_together_get_their_ids_one_at_a_time(client, monkeypatch):
    seen = _overlaps(monkeypatch, ledger, "next_id")
    out = _at_once(*[lambda: client.post("/api/anomalies", json=OBS | {"title": "Logged at the same moment"})] * 3)
    assert max(seen) == 1 and len({r.json()["anomaly_id"] for r in out}) == 3


# ---------------------------------------------------------------- 2, 3: no --force without a copy, and a restore that works
@pytest.mark.parametrize("form", ["sqlite:///file:{}?uri=true", "sqlite+pysqlite:///file:{}?mode=rw&uri=true"])
def test_a_database_named_by_a_file_uri_is_not_wiped_without_a_copy(own_db, monkeypatch, form):  # noqa: F811
    monkeypatch.setenv("TD_DATABASE_URL", form.format(own_db))
    with pytest.raises(OSError, match="sqlite:///"):
        backup_database(os.environ["TD_DATABASE_URL"])
    with pytest.raises(SystemExit, match="nothing was changed"):
        _force(monkeypatch, "--yes")
    assert "Mine" in _titles(own_db)


def test_the_restore_steps_name_every_leftover_file():
    assert all(x in backup.__doc__ for x in ("-journal", "-wal", "-shm"))


# ---------------------------------------------------------------- 4, 5: saved subjects and outside look-ups
def test_saving_a_subject_does_not_hold_up_other_requests(client, monkeypatch):
    monkeypatch.setattr(main.subject_sources, "gather", lambda *a, **k: {"errors": {}})
    real, on_loop = finder.save_subject, []

    def save(*a, **k):
        try:
            asyncio.get_running_loop()
            on_loop.append(True)
        except RuntimeError:
            on_loop.append(False)
        return real(*a, **k)
    monkeypatch.setattr(finder, "save_subject", save)
    seen = _overlaps(monkeypatch, finder, "save_subject")
    out = _at_once(*[lambda: client.post("/api/subjects", json={"query": "Callanish"})] * 3)
    assert [r.status_code for r in out] == [201] * 3 and len({r.json()["subject_id"] for r in out}) == 1
    assert on_loop == [False] * 3 and max(seen) == 1


def test_a_look_up_with_errors_is_tried_again_and_a_good_one_is_kept(client, monkeypatch):
    replies = [{"errors": {"papers": "OpenAlex didn't answer."}}, {"errors": {}, "papers": ["found"]}, {"errors": {"books": "down"}}]
    calls = []
    monkeypatch.setattr(main.subject_sources, "gather", lambda *a, **k: calls.append(1) or replies[len(calls) - 1])
    look = lambda **p: client.get("/api/subject/outside", params={"q": "Avebury ditch", **p}).json()  # noqa: E731
    assert "papers" in look()["errors"]
    assert look()["papers"] == ["found"] and look()["papers"] == ["found"] and len(calls) == 2
    assert "books" in look(fresh=True)["errors"]
    assert look()["papers"] == ["found"] and len(calls) == 3  # a failed refresh doesn't push out the good answer


# ---------------------------------------------------------------- 6, 12: imports, refreshes and the first seeding take turns
def test_nothing_imports_or_refreshes_while_the_atlas_is_first_filled(tmp_path, monkeypatch):
    go, real, refreshed, slept = threading.Event(), main.gazetteer.seed_sites, [], []
    monkeypatch.setattr(main.gazetteer, "seed_sites", lambda s, mode: go.wait(20) if mode == "full" else real(s, mode))
    monkeypatch.setattr(main.gazetteer, "refresh", lambda _f, source, *a: refreshed.append((source, go.is_set())) or {})
    nap = asyncio.sleep

    def sleep(t, *a):
        slept.append(t)
        return nap(0.01 if t == 5 else t, *a)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    with _app(tmp_path, sites_seed="full", sites_refresh_days=7, sites_sources="osm") as c:
        assert _wait(lambda: slept.count(5) > 3) and refreshed == []
        r = c.post("/api/sites/import", json={"source": "wikidata"})
        assert r.status_code == 409 and "still loading" in r.json()["detail"]
        go.set()
        assert _wait(lambda: refreshed == [("osm", True)])
        assert _wait(lambda: c.post("/api/sites/import", json={"source": "wikidata"}).status_code == 202)


def test_two_file_imports_take_turns(client, monkeypatch):
    seen = _overlaps(monkeypatch, main.gazetteer, "merge")
    body = {"filename": "stones.csv", "content": "name,lat,lon\nTwice imported stone,7.25,8.25\n"}
    out = _at_once(*[lambda: client.post("/api/sites/import/file", json=body)] * 3)
    assert [r.status_code for r in out] == [200] * 3 and max(seen) == 1
    assert client.get("/api/sites", params={"q": "Twice imported stone"}).json()["total"] == 1


# ---------------------------------------------------------------- 7, 8, 10: whom the app answers
@pytest.mark.parametrize("entry,host", [("https://pc.tail.ts.net", "pc.tail.ts.net"), ("http://pc.tail.ts.net:8765/", "pc.tail.ts.net:8765"),
                                        ("pc.tail.ts.net/", "pc.tail.ts.net"), ("fd7a::1", "[fd7a::1]:8765"), ("[fd7a::1]", "[fd7a::1]"),
                                        ("FD7A:0:0::1", "[fd7a::1]"), ("http://[fd7a::1]:8765", "[fd7a::1]:8765"), (" PC.tail.ts.net ", "pc.tail.ts.net")])
def test_extra_hosts_may_be_written_the_way_people_write_them(tmp_path, entry, host):
    with _app(tmp_path, allowed_hosts=entry, autoseed=False) as c:
        assert c.get("/api/health", headers={"host": host}).status_code == 200
        assert c.get("/api/health", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("entry", ["*", "*.ts.net", "my pc", "a@b", "fd7a::zz", "https://"])
def test_an_extra_host_that_cannot_work_is_named_in_the_log(caplog, entry):
    with caplog.at_level(logging.WARNING, logger="truth_decoder"):
        gate = main.Gate(None, f"good.example, {entry}")
    assert gate.hosts == {"127.0.0.1", "localhost", "::1", "good.example"}
    assert "TD_ALLOWED_HOSTS" in caplog.text and entry in caplog.text


def test_blank_extra_hosts_say_nothing(caplog):
    main.Gate(None, " , ")
    assert caplog.text == ""


@pytest.mark.parametrize("headers", [[("host", "127.0.0.1:8765"), ("host", "evil.example")], [("host", "evil.example"), ("host", "127.0.0.1:8765")],
                                     [("origin", "https://evil.example"), ("origin", "http://127.0.0.1:8765")]])
def test_repeated_host_or_origin_headers_are_refused(client, headers):
    assert client.post(WRITE, headers=headers).status_code == 400


@pytest.mark.parametrize("path,exempt", [("/docs", True), ("/redoc", True), ("/docs/oauth2-redirect", True), ("/docsx", False), ("/docs/x", False),
                                         ("/redoc.html", False), ("/docs/../app.js", False)])
def test_only_the_api_pages_themselves_may_load_outside_scripts(client, path, exempt):
    assert ("script-src" not in client.get(path).headers["content-security-policy"]) is exempt


# ---------------------------------------------------------------- 9: a key's line taken out of .env
def test_a_key_whose_line_is_removed_is_dropped(tmp_path, monkeypatch, client):
    monkeypatch.setattr(main, "BACKEND_DIR", tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "from-the-computer")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    keys = lambda: client.get("/api/models").json()["keys"]  # noqa: E731
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=in-the-file\n", encoding="utf-8")
    assert (keys()["openai"], keys()["anthropic"]) == (True, True)
    env.write_text("# nothing here now\n", encoding="utf-8")
    assert (keys()["openai"], keys()["anthropic"]) == (True, False)
    env.write_text("ANTHROPIC_API_KEY=in-the-file\n", encoding="utf-8")
    assert keys()["anthropic"]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set-since-on-the-computer")
    env.unlink()
    assert keys()["anthropic"]  # only what the file supplied goes with the file


# ---------------------------------------------------------------- 11: a paper the owner filed before it was shipped
def _ship(gold, doi="10.5555/New.Paper", claim="CLM-RICHAT-001", source="S-new-paper", ev="EV-new-paper"):
    """A newer gold set with one more paper on a claim, cited in the hand-graded verdict."""
    new = copy.deepcopy(gold)
    new["sources"].append({"source_id": source, "kind": "peer_review", "layer": "counter", "title": "The new paper", "authors": ["A. New"], "year": 2026, "doi": doi})
    new["evidence"].append({"evidence_id": ev, "claim_id": claim, "source_id": source, "stance": "refutes", "tier": 2,
                            "evidence_type": "measurement", "summary": "The new paper dated the rock directly."})
    c = next(x for x in new["claims"] if x["claim_id"] == claim)
    c["gold"]["rationale"] += f" A new paper dated the rock [{ev}]."
    return new


def _file(session, doi, claim="CLM-RICHAT-001"):
    from app.evidence import add_evidence

    return add_evidence(session, claim, {"source": {"title": "The new paper", "kind": "peer_review", "layer": "counter", "doi": doi},
                                         "stance": "supports", "evidence_type": "analysis", "summary": "My reading of the new paper."})


@pytest.mark.parametrize("theirs,shipped", [("10.5555/new.paper", "10.5555/New.Paper"), ("10.5555/NEW.PAPER", "https://doi.org/10.5555/new.paper")])
def test_a_paper_the_owner_already_filed_is_not_added_again(session, gold, theirs, shipped):
    mine, new = _file(session, theirs), _ship(gold, shipped)
    n = session.query(EvidenceItem).filter_by(claim_id="CLM-RICHAT-001").count(), session.query(Source).count()
    out = sync_gold(session, new)
    assert (out["evidence"], out["sources"], out["kept"], out["regraded"]) == (0, 0, 1, 1)
    assert (session.query(EvidenceItem).filter_by(claim_id="CLM-RICHAT-001").count(), session.query(Source).count()) == n
    ev = session.get(EvidenceItem, mine["evidence_id"])
    assert (ev.summary, ev.stance, ev.evidence_type, ev.origin) == ("My reading of the new paper.", "supports", "analysis", "manual")
    v0 = session.query(Verdict).filter_by(claim_id="CLM-RICHAT-001", version=0).one()  # its citation leads to the item on file
    assert v0.rationale[-1]["cites"] == [mine["evidence_id"]] and mine["evidence_id"] in v0.cited_evidence and "EV-new-paper" not in v0.cited_evidence
    assert sync_gold(session, new) == {k: 0 for k in out}


def test_the_same_paper_on_another_claim_is_still_added(session, gold):
    _file(session, "10.5555/new.paper", claim="CLM-SPHINX-001")
    out = sync_gold(session, _ship(gold))
    assert (out["evidence"], out["sources"]) == (1, 1)
    assert session.get(EvidenceItem, "EV-new-paper").source_id == "S-new-paper"


def test_a_source_other_shipped_rows_need_is_added_even_so(session, gold):
    _file(session, "10.5555/new.paper")
    new = _ship(gold)
    new["anomalies"][0]["source_ids"] = [*new["anomalies"][0]["source_ids"], "S-new-paper"]
    out = sync_gold(session, new)
    assert (out["evidence"], out["sources"]) == (0, 1) and session.get(Source, "S-new-paper") is not None


def test_shipped_papers_already_on_file_stay_when_the_owner_files_them_too(session, gold):
    new = _ship(gold)
    sync_gold(session, new)
    _file(session, "10.5555/new.paper")
    out = sync_gold(session, new)
    assert out == {k: 0 for k in out} and session.get(EvidenceItem, "EV-new-paper") is not None


# ---------------------------------------------------------------- the switches of the browser tests survive the isolation
def test_the_browser_tests_can_be_switched_on():
    code = "import os; import tests.conftest; print(sorted(k for k in os.environ if k in ('TD_BROWSER_TESTS', 'TD_BROWSER_BASE', 'TD_K_PER_LAYER')))"
    out = subprocess.run([sys.executable, "-c", code], cwd=main.BACKEND_DIR, capture_output=True, text=True,
                         env=os.environ | {"TD_BROWSER_TESTS": "1", "TD_BROWSER_BASE": "http://127.0.0.1:1", "TD_K_PER_LAYER": "9"})
    assert out.stdout.strip() == "['TD_BROWSER_BASE', 'TD_BROWSER_TESTS']", out.stderr
