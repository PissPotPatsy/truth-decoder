"""Audit fixes in the service core: corrections reach existing archives, and the app only answers its own computer."""
import asyncio
import copy
import csv
import io
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import anomalies as ledger
from app import main
from app import search as finder
from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.embed import HashEmbedder
from app.llm import FakeLLM, LLMResponseError, LLMUnavailable
from app.main import create_app
from app.models import Anomaly, Chunk, Claim, Edge, EvidenceItem, GoldSnapshot, LexiconEntry, Site, SiteImport, Source, Verdict
from app.seed import BASELINE_PATH, load_gold, seed, sync_gold
from scripts import backup, seed_db, verify_sources
from tests import conftest

def _pick(items, key, value):
    return next(x for x in items if x[key] == value)


def _card(session, anomaly_id):
    session.expire_all()
    row = session.get(Anomaly, anomaly_id)
    return ledger.to_dict(session, row, full=False) | {"history": row.history, "checks": row.checks}


def _corrected(gold):
    """A newer gold set that corrects one row of every kind. Returns it with the rows it changed."""
    new = copy.deepcopy(gold)
    a = new["anomalies"][0]
    a |= {"status": "explained" if a["status"] != "explained" else "open", "status_note": "A corrected note."}
    e = new["evidence"][0]
    e |= {"summary": "A corrected summary of the study.", "evidence_type": "testimony", "tier": 6, "stance": "context"}
    s = _pick(new["sources"], "source_id", e["source_id"])
    s |= {"authors": ["Corrected, A."], "title": "A corrected title", "year": 1999, "doi": "10.1234/corrected"}
    c = new["claims"][0]
    c |= {"text": "The corrected wording of the claim."}
    c["gold"] |= {"would_change_if": "A corrected test.", "open_questions": ["A corrected question?"]}
    new["edges"][0]["note"] = "A corrected link note."
    new["lexicon"][0]["note"] = "A corrected lexicon note."
    return new, a, e, s, c


# ---------------------------------------------------------------- R-02: corrections reach existing databases
def test_corrections_reach_rows_nobody_touched(session, gold):
    new, a, e, s, c = _corrected(gold)
    sync_gold(session, new)
    session.expire_all()

    src = session.get(Source, s["source_id"])
    assert (src.authors, src.title, src.year, src.doi) == (["Corrected, A."], "A corrected title", 1999, "10.1234/corrected")
    ev = session.get(EvidenceItem, e["evidence_id"])
    assert (ev.summary, ev.evidence_type, ev.tier, ev.stance) == ("A corrected summary of the study.", "testimony", 6, "context")
    assert session.get(Claim, c["claim_id"]).text == "The corrected wording of the claim."
    an = session.get(Anomaly, a["anomaly_id"])
    assert (an.status, an.status_note) == (a["status"], "A corrected note.")
    v0 = session.query(Verdict).filter_by(claim_id=c["claim_id"], version=0).one()
    assert (v0.would_change_if, v0.open_questions) == ("A corrected test.", ["A corrected question?"])
    x = new["edges"][0]
    assert session.query(Edge).filter_by(src=x["src"], dst=x["dst"], rel=x["rel"]).one().note == "A corrected link note."
    assert session.query(LexiconEntry).filter_by(esoteric=new["lexicon"][0]["esoteric"]).first().note == "A corrected lexicon note."


def test_corrected_text_is_searched_and_embedded_again(session, gold, embedder):
    new, _a, e, _s, c = _corrected(gold)
    chunk_id = f"CH-{e['evidence_id']}"
    assert session.get(Chunk, chunk_id).embedding and session.get(Claim, c["claim_id"]).embedding is not None
    sync_gold(session, new)
    session.expire_all()
    chunk = session.get(Chunk, chunk_id)
    assert chunk.text == "A corrected title (1999): A corrected summary of the study."
    assert chunk.embedding is None and session.get(Claim, c["claim_id"]).embedding is None


def test_a_second_sync_changes_nothing_and_keeps_the_history(session, gold):
    new, a, *_ = _corrected(gold)
    before = len(session.get(Anomaly, a["anomaly_id"]).history)
    first = sync_gold(session, new)
    assert first["corrected"] == 6
    history = session.get(Anomaly, a["anomaly_id"]).history
    assert len(history) == before + 1 and history[-1]["status"] == a["status"]
    assert sync_gold(session, new) == {k: 0 for k in first}
    assert session.get(Anomaly, a["anomaly_id"]).history == history


def test_an_anomaly_the_owner_edited_is_left_alone(session, gold):
    new, a, *_ = _corrected(gold)
    ledger.update(session, a["anomaly_id"], {"why_it_matters": "My own reading of this."})
    before = _card(session, a["anomaly_id"])
    out = sync_gold(session, new)
    assert out["kept"] == 1
    assert _card(session, a["anomaly_id"]) == before


def test_a_status_the_owner_set_back_by_hand_is_still_theirs(session, gold):
    new, a, *_ = _corrected(gold)
    old = _pick(gold["anomalies"], "anomaly_id", a["anomaly_id"])["status"]
    other = next(s for s in ledger.STATUSES if s not in (old, a["status"]))
    ledger.update(session, a["anomaly_id"], {"status": other})
    ledger.update(session, a["anomaly_id"], {"status": old}, "I looked again.")
    sync_gold(session, new)
    assert session.get(Anomaly, a["anomaly_id"]).status == old


def test_a_note_the_owner_added_survives_a_correction(session, gold):
    new, a, *_ = _corrected(gold)
    ledger.update(session, a["anomaly_id"], {}, "Asked the museum about this.")
    sync_gold(session, new)
    row = session.get(Anomaly, a["anomaly_id"])
    assert row.status == a["status"] and "Asked the museum about this." in [h["note"] for h in row.history]


def test_edited_sources_claims_and_evidence_are_left_alone(session, gold):
    new, _a, e, s, c = _corrected(gold)
    session.get(Source, s["source_id"]).title = "My title"
    session.get(EvidenceItem, e["evidence_id"]).summary = "My summary of it."
    session.get(Claim, c["claim_id"]).text = "My wording."
    session.commit()
    sync_gold(session, new)
    session.expire_all()
    src, ev = session.get(Source, s["source_id"]), session.get(EvidenceItem, e["evidence_id"])
    old_s, old_e = _pick(gold["sources"], "source_id", s["source_id"]), _pick(gold["evidence"], "evidence_id", e["evidence_id"])
    assert (src.title, src.authors, src.year) == ("My title", old_s["authors"], old_s["year"])
    assert (ev.summary, ev.stance, ev.evidence_type) == ("My summary of it.", old_e["stance"], old_e["evidence_type"])
    assert session.get(Claim, c["claim_id"]).text == "My wording."


def test_rows_the_owner_added_and_model_verdicts_stay(session, gold):
    from app.evidence import add_evidence

    new, _a, e, s, c = _corrected(gold)
    mine = add_evidence(session, c["claim_id"], {"source_id": s["source_id"], "stance": "supports", "evidence_type": "measurement",
                                                 "summary": "What I measured myself."})
    ano = _card(session, ledger.create(session, {"title": "Mine", "observation": "Something I saw myself."})["anomaly_id"])
    session.add(Verdict(claim_id=c["claim_id"], version=1, status="graded", grade="speculative", confidence=0.6, judged_by="fake:x"))
    session.commit()
    sync_gold(session, new)
    session.expire_all()
    ev = session.get(EvidenceItem, mine["evidence_id"])
    assert (ev.summary, ev.stance, ev.tier, ev.origin) == ("What I measured myself.", "supports", 2, "manual")
    assert session.get(Chunk, f"CH-{mine['evidence_id']}").text == "A corrected title (1999): What I measured myself."
    assert _card(session, ano["anomaly_id"]) == ano
    assert [(v.version, v.grade) for v in session.query(Verdict).filter_by(claim_id=c["claim_id"]).order_by(Verdict.version)][1] == (1, "speculative")


def test_a_corrected_citation_drops_the_old_check_but_other_checks_stay(session, gold):
    new, _a, e, s, _c = _corrected(gold)
    other = next(x for x in gold["sources"] if x["source_id"] != s["source_id"] and not x.get("is_retracted"))
    _pick(new["sources"], "source_id", other["source_id"])["authors"] = ["Someone, E."]
    for sid in (s["source_id"], other["source_id"]):
        row = session.get(Source, sid)
        row.needs_verification, row.verify_note, row.cited_by_count = True, "The DOI resolves to a different work.", 12
        row.external_ids = {"openalex": "W1"}
    session.get(Source, other["source_id"]).is_retracted = True
    session.commit()
    sync_gold(session, new)
    session.expire_all()
    fixed, checked = session.get(Source, s["source_id"]), session.get(Source, other["source_id"])
    assert (fixed.needs_verification, fixed.verify_note, fixed.external_ids, fixed.cited_by_count) == (s.get("needs_verification", False), None, {}, None)
    assert checked.authors == ["Someone, E."]
    assert (checked.is_retracted, checked.external_ids, checked.cited_by_count) == (True, {"openalex": "W1"}, 12)


def test_a_retraction_found_by_the_source_check_is_not_undone(session, gold):
    new = copy.deepcopy(gold)
    e = next(x for x in new["evidence"] if x["tier"] < 6 and not x.get("checks"))
    e["summary"] = "A corrected summary."
    src, ev = session.get(Source, e["source_id"]), session.get(EvidenceItem, e["evidence_id"])
    src.is_retracted, ev.tier, ev.checks = True, 6, {"retracted": True}
    session.commit()
    sync_gold(session, new)
    session.expire_all()
    ev = session.get(EvidenceItem, e["evidence_id"])
    assert (ev.summary, ev.tier, ev.checks) == ("A corrected summary.", 6, {"retracted": True})


def test_a_database_from_before_snapshots_uses_the_first_shipped_set(session, gold):
    """Databases made before this change carry no snapshot: the set first shipped is what their rows are compared with."""
    first = load_gold(BASELINE_PATH)
    seed(session, first, force=True)
    session.query(GoldSnapshot).delete()
    edited = first["anomalies"][1]["anomaly_id"]
    ledger.update(session, edited, {"status_note": "My own note."})
    new, a, e, s, c = _corrected(first)
    new["anomalies"][1]["status_note"] = "A shipped note."
    sync_gold(session, new)
    session.expire_all()
    assert session.get(Source, s["source_id"]).title == "A corrected title"
    assert session.get(Anomaly, a["anomaly_id"]).status == a["status"]
    assert session.get(Anomaly, edited).status_note == "My own note."
    assert session.query(GoldSnapshot).count() == 1


def test_an_edit_stays_the_owners_through_later_updates(session, gold):
    new, a, *_ = _corrected(gold)
    ledger.update(session, a["anomaly_id"], {"status_note": "My own note."})
    sync_gold(session, new)
    newer = copy.deepcopy(new)
    newer["anomalies"][0]["status_note"] = "Corrected once more."
    sync_gold(session, newer)
    assert session.get(Anomaly, a["anomaly_id"]).status_note == "My own note."


# ---------------------------------------------------------------- SEC-1, SEC-4, SEC-10: who may ask, and how much
HOME = "http://127.0.0.1:8765"
WRITE = "/api/trace/CLM-RICHAT-001"


def _app(folder, raise_errors=False, **overrides):
    """An app on its own database file. Hosts beyond this computer are off unless a test asks for them."""
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{folder / 'td.db'}", "llm_mode": "fake", "allowed_hosts": "", **overrides})
    return TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder()), base_url=HOME, raise_server_exceptions=raise_errors)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with _app(tmp_path_factory.mktemp("core")) as c:
        yield c


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "LOCALHOST", "[::1]:8765", "127.0.0.1"])
def test_this_computers_names_are_answered(client, host):
    assert client.get("/api/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example:8765", "127.0.0.1.evil.example", "localhost.evil.example", "testserver", "", "[::1", "evil@127.0.0.1x"])
def test_other_hosts_are_refused(client, host):
    r = client.get("/api/health", headers={"host": host})
    assert r.status_code == 400 and "TD_ALLOWED_HOSTS" in r.json()["detail"]


def test_extra_hosts_are_a_setting(tmp_path):
    with _app(tmp_path, allowed_hosts="my-pc.tail1234.ts.net, 192.168.1.20") as c:
        for host in ("my-pc.tail1234.ts.net", "192.168.1.20:8765", "127.0.0.1:8765"):
            assert c.get("/api/health", headers={"host": host}).status_code == 200
        assert c.get("/api/health", headers={"host": "192.168.1.21"}).status_code == 400
        assert c.post(WRITE, headers={"host": "my-pc.tail1234.ts.net", "origin": "https://my-pc.tail1234.ts.net"}).status_code == 200


@pytest.mark.parametrize("headers", [{"origin": "https://evil.example"}, {"origin": "null"}, {"origin": "http://localhost:1420"},
                                     {"origin": "tauri://localhost"}, {"origin": "http://127.0.0.1:9999"}, {"sec-fetch-site": "cross-site"},
                                     {"sec-fetch-site": "same-site"}])
def test_other_pages_cannot_write(client, headers):
    before = client.get("/api/claims/CLM-RICHAT-001").json()["history"]
    for url in (WRITE, "/api/adjudicate/CLM-RICHAT-001"):
        assert client.post(url, headers=headers | {"content-type": "text/plain"}).status_code == 403
    assert client.delete("/api/analyses/1", headers=headers).status_code == 403
    assert client.get("/api/claims/CLM-RICHAT-001").json()["history"] == before


@pytest.mark.parametrize("headers", [{}, {"origin": HOME}, {"origin": HOME, "sec-fetch-site": "same-origin"}, {"sec-fetch-site": "none"}])
def test_the_app_and_local_tools_can_write(client, headers):
    assert client.post(WRITE, headers=headers).status_code == 200


def test_listed_origins_keep_read_access(client):
    r = client.get("/api/graph.json", headers={"origin": "http://localhost:1420", "sec-fetch-site": "same-site"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "http://localhost:1420"
    assert "access-control-allow-origin" not in client.get("/api/graph.json", headers={"origin": "https://evil.example"}).headers


def test_very_large_requests_are_refused_before_they_are_read(client):
    r = client.post("/api/decode", content=b"x", headers={"content-length": "60000001", "content-type": "application/json"})
    assert r.status_code == 413 and "too large" in r.json()["detail"]


def test_a_large_request_without_a_length_is_cut_off(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_BODY", 1000)
    sent = []

    def chunks():
        for _ in range(50):
            sent.append(1)
            yield b" " * 100
    assert client.post("/api/decode", content=chunks(), headers={"content-type": "application/json"}).status_code == 413
    assert client.post("/api/decode", json={"text": "y" * 500}).status_code == 200


def test_pages_carry_protective_headers(client):
    for url in ("/", "/api/health", "/app.js", "/api/claims/NOPE"):
        h = client.get(url).headers
        csp = h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert "script-src 'self';" in csp and "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    for url in ("/docs", "/redoc"):  # these pages load their scripts from a public host
        h = client.get(url).headers
        assert "script-src" not in h.get("content-security-policy", "") and h["x-frame-options"] == "DENY"


# ---------------------------------------------------------------- API-2, API-6, API-9, SEC-6: odd input is a 422, never a 500
LONE = "\ud800"
OBS = {"title": "An odd one", "observation": "Something that was seen."}
EVID = {"stance": "supports", "summary": "A sentence about the claim."}


def _post(client, url, body, method="POST"):
    """Send JSON exactly as Python writes it: escaped lone surrogates, NaN and Infinity included."""
    return client.request(method, url, content=json.dumps(body), headers={"content-type": "application/json"})


@pytest.mark.parametrize("url,body", [
    ("/api/anomalies", OBS | {"standard_explanations": [LONE]}),
    ("/api/anomalies", OBS | {"alternative_explanations": [LONE]}),
    ("/api/anomalies", OBS | {"claim_ids": [LONE]}),
    ("/api/sites", {"name": "Odd stone", "lat": 1, "lon": 1, "alt_names": [LONE]}),
    ("/api/claims/CLM-RICHAT-001/evidence", EVID | {"source": {"title": "A paper", "authors": [LONE]}}),
    ("/api/claims/CLM-RICHAT-001/evidence", EVID | {"source": {"title": "A paper", "external_ids": {"x": LONE}}}),
    ("/api/claims/CLM-RICHAT-001/evidence", EVID | {"source": {"title": "A paper", "cited_by_count": 10 ** 30}}),
    ("/api/decode", {"text": "The pyramids are old.", "originator": LONE}),
    ("/api/sky/alignment", {"site": {"lat": 30, "lon": float("nan")}, "targets": [{"star": "Sirius", "value": 40}]}),
    ("/api/sky/alignment", {"site": {"lat": 30}, "years": [float("nan")], "targets": [{"star": "Sirius", "value": 40}]}),
    ("/api/sky/alignment", {"site": {"lat": 30}, "years": [1e12], "targets": [{"star": "Sirius", "value": 40}]}),
    ("/api/sky/alignment", {"site": {"lat": float("nan")}, "targets": [{"star": "Sirius", "value": 40}]}),
    ("/api/sky/matches", {"lat": 30, "year": -2500, "value": 45, "max_vmag": float("nan")}),
    ("/api/sky/matches", {"lat": 30, "year": -2500, "value": 45, "max_vmag": float("-inf")}),
    ("/api/sky/compute", {"lat": 30, "year": float("nan")}),
    ("/api/sky/compute", {"lat": 30, "year": -2500, "mag_limit": float("nan")}),
    ("/api/analyses", {"skill": "esoteric-truth-decoder", "text": LONE}),
])
def test_odd_values_are_refused(client, url, body):
    assert _post(client, url, body).status_code == 422
    assert client.get("/api/anomalies").status_code == 200


def test_an_odd_edit_does_not_break_the_ledger(client):
    aid = client.post("/api/anomalies", json=OBS).json()["anomaly_id"]
    assert _post(client, f"/api/anomalies/{aid}", {"standard_explanations": [LONE]}, "PATCH").status_code == 422
    assert client.get("/api/anomalies").status_code == 200


@pytest.mark.parametrize("url", [
    "/api/sites/points?new_days=99999999999", "/api/sites/points?date_from=99999999999999999999999",
    "/api/sites?date_from=99999999999999999999999", "/api/sites?date_to=-99999999999999999999999",
    "/api/sites?offset=99999999999999999999999", "/api/analyses/99999999999999999999999",
    "/api/sky/precession?from_year=nan&to_year=nan", "/api/sky/precession?at=inf", "/api/sky/precession?at=nan"])
def test_out_of_range_numbers_are_refused(client, url):
    assert client.get(url).status_code == 422


def test_a_refused_request_is_explained_but_not_echoed(client):
    r = client.post("/api/anomalies", json=OBS | {"title": "secret-value " * 40})
    assert r.status_code == 422 and "secret-value" not in r.text
    assert set(r.json()["detail"][0]) == {"type", "loc", "msg"}
    assert _post(client, "/api/anomalies", OBS | {LONE: 1}).status_code == 422


@pytest.mark.parametrize("name,content", [
    ("deep.json", "[" * 200_000), ("deep.json", '{"a":' * 200_000), ("odd.geojson", '{"type": "FeatureCollection", "features": [1]}'),
    ("odd.geojson", "[1]"), ("wide.csv", "name,lat,lon\n" + "x" * 140_000 + ",1,1\n"), ("bad.kml", "<kml"), ("bad.json", "{")],
    ids=["deep-list", "deep-object", "odd-feature", "list-geojson", "wide-csv", "cut-kml", "cut-json"])
def test_unreadable_files_are_explained(client, name, content):
    r = client.post("/api/sites/import/file", json={"filename": name, "content": content})
    assert r.status_code == 422 and r.json()["detail"].startswith((f"Couldn't read {name}", "No sites found in the file."))


def test_a_bad_model_choice_is_explained(tmp_path):
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "live", "model_config_path": str(tmp_path / "m.json"),
                                     "allowed_hosts": "testserver"})
    with TestClient(create_app(settings=s), raise_server_exceptions=False) as c:
        good = c.get("/api/models").json()["roles"]
        for body in ({"roles": {"judge": "x"}}, {"roles": {"oracle": {"provider": "ollama", "model": "x"}}}, {"embed": {"provider": [1], "model": "x"}},
                     {"roles": {"judge": {"provider": "ollama", "model": LONE}}}, {"jury": {"jurors": [{"provider": "ollama", "model": LONE}]}}):
            assert _post(c, "/api/models", body, "PUT").status_code == 422, body
        assert c.get("/api/models").json()["roles"] == good
        assert c.put("/api/models", json={"roles": {"judge": {"provider": "ollama", "model": "new"}}}).json()["roles"] == good | {"judge": {"provider": "ollama", "model": "new"}}


# ---------------------------------------------------------------- SEC-7: spreadsheets must not run a site's name
def test_exported_text_is_never_a_formula(client):
    names = ["=HYPERLINK(1)", "+cmd stones", "-cmd stones", "@SUM stones"]
    for i, n in enumerate(names):
        client.post("/api/sites", json={"name": n, "lat": -10 - i, "lon": -20 - i, "mainstream_date": {"from": "-2500"}})
    rows = {r["name"]: r for r in csv.DictReader(io.StringIO(client.get("/api/sites/export.csv?q=stones").text))}
    rows |= {r["name"]: r for r in csv.DictReader(io.StringIO(client.get("/api/sites/export.csv?q=hyperlink").text))}
    for i, n in enumerate(names):
        row = rows["'" + n]
        assert (row["lat"], row["mainstream_from"]) == (f"{-10.0 - i}", "-2500")


# ---------------------------------------------------------------- API-3: atlas records from before objects existed
def test_records_without_a_category_get_one(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    engine = make_engine(url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        for sid in ("SITE-1", "OBJ-1"):
            s.add(Site(site_id=sid, name=sid))
        s.commit()
    with engine.begin() as con:
        con.execute(text("DROP INDEX ix_site_category"))
        con.execute(text("ALTER TABLE site DROP COLUMN category"))
    engine.dispose()
    engine = make_engine(url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        assert {x.site_id: x.category for x in s.query(Site)} == {"SITE-1": "site", "OBJ-1": "object"}
        s.get(Site, "SITE-1").category = "object"  # a value on file is never replaced
        s.commit()
    init_db(engine)
    with make_session_factory(engine)() as s:
        assert s.get(Site, "SITE-1").category == "object"


# ---------------------------------------------------------------- OPS-3, OPS-11, OPS-12: background work
def _wait(check, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def test_one_failing_source_does_not_stop_the_refresh(tmp_path, monkeypatch, caplog):
    seen = []

    def refresh(_factory, source, *_a):
        seen.append(source)
        if source == "wikidata":
            raise TypeError("odd record")
        return {}
    monkeypatch.setattr(main.gazetteer, "refresh", refresh)
    with _app(tmp_path, sites_refresh_days=7, sites_sources="wikidata,osm") as c:
        assert _wait(lambda: "osm" in seen)
        err = c.get("/api/sites/facets").json()["refresh"]["last_error"]
    assert err["source"] == "wikidata" and "odd record" not in err["error"]
    assert "odd record" in caplog.text


def test_one_failing_subject_does_not_stop_the_others(tmp_path, monkeypatch, caplog):
    due = [finder.Subject(subject_id="SUB-1"), finder.Subject(subject_id="SUB-2")]
    monkeypatch.setattr(finder, "due_subjects", lambda s, days: due)
    seen, real = [], asyncio.sleep

    def check(s, sub, data, **_k):
        seen.append(sub.subject_id)
        raise RuntimeError("database is locked")
    monkeypatch.setattr(finder, "check_subject", check)
    monkeypatch.setattr(main.subject_sources, "gather", lambda *a, **k: {})
    monkeypatch.setattr(asyncio, "sleep", lambda t, *a: real(min(t, 0.01) if t == 5 else t, *a))
    app = _app(tmp_path, subjects_check_days=7)
    engine = make_engine(f"sqlite:///{tmp_path / 'td.db'}")
    with make_session_factory(engine)() as s:
        s.add_all([finder.Subject(subject_id=x.subject_id, query=x.subject_id) for x in due])
        s.commit()
    with app:
        assert _wait(lambda: seen == ["SUB-1", "SUB-2"])
    assert "database is locked" in caplog.text


def test_a_failed_refresh_is_forgotten_once_the_source_works_again(client, monkeypatch):
    answers = {"wikidata": main.site_sources.FetchError("offline"), "osm": None}

    def refresh(_factory, source, *_a):
        if answers[source]:
            raise answers[source]
        return {}
    monkeypatch.setattr(main.gazetteer, "refresh", refresh)
    state = lambda: client.get("/api/sites/imports").json()  # noqa: E731

    def run(source):
        assert _wait(lambda: state()["running"] is None)
        assert client.post("/api/sites/import", json={"source": source}).status_code == 202
        assert _wait(lambda: state()["running"] is None)
        return state()["last_error"]
    assert run("wikidata") == {"source": "wikidata", "error": "offline"}
    assert run("osm") == {"source": "wikidata", "error": "offline"}  # another source working says nothing about this one
    answers["wikidata"] = None
    assert run("wikidata") is None


STOP = """
import sys, threading, time
import uvicorn
from app import main, sites
def slow(*a, **k):
    print("importing", flush=True)
    time.sleep(60)
sites.refresh = slow
uvicorn.run(main.create_app(), host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
"""


@pytest.mark.skipif(sys.platform == "win32", reason="sends the Ctrl+C signal the POSIX way")
def test_ctrl_c_does_not_wait_for_an_import(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ | {"TD_DATABASE_URL": f"sqlite:///{tmp_path / 'td.db'}", "TD_LLM_MODE": "fake", "TD_SITES_REFRESH_DAYS": "7",
                        "TD_SITES_SOURCES": "osm", "TD_SITES_SEED": "none", "PYTHONPATH": str(main.BACKEND_DIR)}
    p = subprocess.Popen([sys.executable, "-c", STOP, str(port)], cwd=main.BACKEND_DIR, env=env, stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "importing"
        time.sleep(0.5)
        p.send_signal(signal.SIGINT)
        p.wait(timeout=8)
    finally:
        p.kill()
        p.stdout.close()


# ---------------------------------------------------------------- API-7: the same request twice at once
def _twice(fn, n=6):
    gate, out = threading.Barrier(n), []

    def go():
        gate.wait()
        out.append(fn())
    threads = [threading.Thread(target=go) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


def test_identical_anomalies_at_once_are_all_saved(client):
    out = _twice(lambda: client.post("/api/anomalies", json=OBS | {"title": "Logged by several people"}))
    assert [r.status_code for r in out] == [201] * 6
    assert len({r.json()["anomaly_id"] for r in out}) == 6


def test_identical_sites_at_once_become_one(client):
    out = _twice(lambda: client.post("/api/sites", json={"name": "Twice reported stone", "lat": 12.5, "lon": 33.5}))
    assert [r.status_code for r in out] == [201] * 6
    assert len({r.json()["site_id"] for r in out}) == 1


# ---------------------------------------------------------------- DOC-3, OPS-13: backend/.env
def test_a_blank_line_in_env_does_not_hide_the_computers_own_key(tmp_path, monkeypatch, client):
    monkeypatch.setattr(main, "BACKEND_DIR", tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "from-the-computer")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    keys = lambda: client.get("/api/models").json()["keys"]  # noqa: E731
    (tmp_path / ".env").write_text("OPENAI_API_KEY=\nANTHROPIC_API_KEY=added-later\n", encoding="utf-8")
    assert (keys()["openai"], keys()["anthropic"]) == (True, True)
    assert os.environ["OPENAI_API_KEY"] == "from-the-computer" and os.environ["ANTHROPIC_API_KEY"] == "added-later"
    (tmp_path / ".env").write_text("OPENAI_API_KEY=\nANTHROPIC_API_KEY=\n", encoding="utf-8")
    assert (keys()["openai"], keys()["anthropic"]) == (True, False)  # a key taken out of the file is dropped, as before


def test_only_keys_are_read_again_from_env(tmp_path, monkeypatch, client):
    monkeypatch.setattr(main, "BACKEND_DIR", tmp_path)
    (tmp_path / ".env").write_text("TD_SITES_REFRESH_DAYS=7\n", encoding="utf-8")
    client.get("/api/models")
    assert os.environ["TD_SITES_REFRESH_DAYS"] == "0"  # other settings are read when the app starts, not halfway


def test_env_files_saved_by_windows_tools_are_read(tmp_path):
    for enc in ("utf-8", "utf-8-sig", "utf-16"):
        (tmp_path / ".env").write_text("TD_K_PER_LAYER=4\n", encoding=enc)
        assert main.read_env(tmp_path / ".env") == {"TD_K_PER_LAYER": "4"}
    (tmp_path / ".env").write_bytes(b"TD_X=\xff\xfa\n")
    with pytest.raises(ValueError, match="UTF-8"):
        main.read_env(tmp_path / ".env")
    assert main.read_env(tmp_path / "none.env") == {}


# ---------------------------------------------------------------- OPS-7: --force keeps a copy and asks first
@pytest.fixture
def own_db(tmp_path, monkeypatch, gold):
    path = tmp_path / "td.db"
    monkeypatch.setenv("TD_DATABASE_URL", f"sqlite:///{path}")
    engine = make_engine(f"sqlite:///{path}")
    init_db(engine)
    with make_session_factory(engine)() as s:
        seed(s, gold)
        ledger.create(s, {"title": "Mine", "observation": "Something I saw myself."})
    engine.dispose()
    return path


def _titles(path):
    con = sqlite3.connect(path)
    try:
        return {t for (t,) in con.execute("SELECT title FROM anomaly")}
    finally:
        con.close()


def _force(monkeypatch, *args, answer=None):
    monkeypatch.setattr(sys, "argv", ["seed_db", "--force", *args])

    def ask(_prompt=""):
        if answer is None:
            raise EOFError
        return answer
    monkeypatch.setattr("builtins.input", ask)
    seed_db.main()


@pytest.mark.parametrize("answer", ["", "n", "y", None])
def test_force_stops_unless_yes_is_typed(own_db, monkeypatch, capsys, answer):
    with pytest.raises(SystemExit):
        _force(monkeypatch, answer=answer)
    assert "Mine" in _titles(own_db)
    assert list(own_db.parent.glob("td-*.db")) == []


@pytest.mark.parametrize("args,answer", [((), "yes"), (("--yes",), None)])
def test_force_backs_up_first_and_says_where(own_db, monkeypatch, capsys, args, answer):
    _force(monkeypatch, *args, answer=answer)
    (copy_path,) = own_db.parent.glob("td-*.db")
    assert "Mine" in _titles(copy_path) and "Mine" not in _titles(own_db)
    assert str(copy_path) in capsys.readouterr().out


def test_force_changes_nothing_when_the_copy_fails(own_db, monkeypatch):
    monkeypatch.setattr(seed_db, "backup_database", lambda url: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(SystemExit, match="disk full"):
        _force(monkeypatch, "--yes")
    assert "Mine" in _titles(own_db)


def test_a_backup_can_be_made_on_its_own(own_db, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["backup"])
    backup.main()
    (copy_path,) = own_db.parent.glob("td-*.db")
    assert _titles(copy_path) == _titles(own_db) and str(copy_path) in capsys.readouterr().out
    monkeypatch.setenv("TD_DATABASE_URL", "sqlite:///./no-such-file.db")
    with pytest.raises(SystemExit):
        backup.main()


def test_an_import_cut_off_by_closing_the_app_is_not_shown_as_running(tmp_path):
    with _app(tmp_path):
        pass
    engine = make_engine(f"sqlite:///{tmp_path / 'td.db'}")
    with make_session_factory(engine)() as s:
        s.add(SiteImport(source="refresh:osm", status="running"))
        s.commit()
    with _app(tmp_path) as c:
        assert c.get("/api/sites/imports").json()["imports"][0]["status"] == "interrupted"


# ---------------------------------------------------------------- T2: the tests themselves stay off the network and out of backend/.env
def test_the_test_run_is_cut_off_from_the_network():
    for call in (lambda: socket.create_connection(("example.com", 80), timeout=2), lambda: socket.create_connection(("192.0.2.1", 80), timeout=2),
                 lambda: socket.getaddrinfo("example.com", 443)):
        with pytest.raises(conftest.NetworkUsed):
            call()
    assert len(conftest.ATTEMPTS) == 3
    conftest.ATTEMPTS.clear()  # deliberate; any other attempt fails the test that made it


def test_the_test_run_ignores_the_owners_env_file(tmp_path):
    import dotenv

    assert dotenv.load_dotenv(conftest.OWN_ENV) is False and dotenv.dotenv_values(conftest.OWN_ENV) == {}
    (tmp_path / ".env").write_text("A_TEST_VALUE=1\n", encoding="utf-8")
    assert dotenv.dotenv_values(tmp_path / ".env") == {"A_TEST_VALUE": "1"}
    assert [k for k in os.environ if k.endswith("_API_KEY") and os.environ[k]] == []


# ---------------------------------------------------------------- what the sky and atlas changes need from the service
def test_star_matches_sample_a_period_that_holds_the_date(client):
    for year in (-15000, 2600):
        b = client.post("/api/sky/matches", json={"lat": 30, "year": year, "value": 90}).json()["baseline"]
        assert b["from_year"] <= year <= b["to_year"]
    usual = client.post("/api/sky/matches", json={"lat": 30, "year": -2500, "value": 90}).json()["baseline"]
    assert (usual["from_year"], usual["to_year"]) == (-11999, 2000)


def test_the_geojson_export_credits_openstreetmap(client):
    assert "ODbL" in client.get("/api/sites/export.geojson?q=stonehenge").json()["attribution"]


def test_a_subject_saved_under_the_old_spelling_rules_is_found(tmp_path):
    with _app(tmp_path) as c:
        engine = make_engine(f"sqlite:///{tmp_path / 'td.db'}")
        with make_session_factory(engine)() as s:
            s.add_all([finder.Subject(subject_id="SUB-OLD", query="Jelling sten på Færøerne"),
                       finder.Subject(subject_id="SUB-GOD", query="Mercury", qid="Q1150"), finder.Subject(subject_id="SUB-PLANET", query="Mercury", qid="Q308")])
            s.commit()
        found = lambda **p: (c.get("/api/subjects/find", params=p).json()["subject"] or {}).get("subject_id")  # noqa: E731
        assert found(q="jelling sten på færøerne") == "SUB-OLD"
        assert (found(q="Mercury", qid="Q308"), found(q="Mercury", qid="Q1150"), found(q="Nowhere")) == ("SUB-PLANET", "SUB-GOD", None)
        assert c.get("/api/subjects/find", params={"q": "Mercury", "qid": "x"}).status_code == 422


def test_only_a_background_check_keeps_what_was_not_seen_yet(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(finder, "check_subject", lambda s, sub, data, keep_unseen=False: calls.append(keep_unseen) or {})
    monkeypatch.setattr(main.subject_sources, "gather", lambda *a, **k: {})
    app = _app(tmp_path, subjects_check_days=7)
    engine = make_engine(f"sqlite:///{tmp_path / 'td.db'}")
    with make_session_factory(engine)() as s:
        s.add(finder.Subject(subject_id="SUB-1", query="Giza"))
        s.commit()
    with app as c:
        assert _wait(lambda: calls == [True])
        assert c.post("/api/subjects/SUB-1/check").status_code == 200
    assert calls == [True, False]


def test_search_words_are_rebuilt_without_autoseed(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(main.gazetteer, "rebuild_search_text", lambda s: calls.append(1) or 0)
    with _app(tmp_path, autoseed=False):
        assert calls == [1]


# ---------------------------------------------------------------- what the grading pipeline needs from the service
class FourClaims(FakeLLM):
    """Finds four claims in the text."""

    def _extract(self, p):
        return {"claims": [{"text": f"The {x} stones of Marrow Hill ring at midsummer.", "claim_type": "metaphysical" if x != "third" else "empirical_world"}
                           for x in ("first", "second", "third", "fourth")]}


@pytest.mark.parametrize("fault", [LLMUnavailable("The model stopped answering."), LLMResponseError("The answer made no sense.")])
def test_one_failing_verdict_does_not_lose_the_others(tmp_path, monkeypatch, fault):
    real = main.adjudicate

    def judge(s, claim_id, *a):
        if "third" in s.get(Claim, claim_id).text:
            raise fault
        return real(s, claim_id, *a)
    monkeypatch.setattr(main, "adjudicate", judge)
    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    with TestClient(create_app(settings=s, llm=FourClaims(), embedder=HashEmbedder())) as c:
        r = c.post("/api/decode", json={"text": "Four claims about stones."})
    items = r.json()["claims"]
    assert r.status_code == 200 and len(items) == 4 and all("similar_to" in x for x in items)
    assert [x.get("error") for x in items] == [None, None, str(fault), None]
    assert items[2]["verdict"] is None and all(items[i]["verdict"]["grade"] == "untestable" for i in (0, 1, 3))


def _reject(session, claim_id, grade="contradicted"):
    """A verdict as older versions stored it: the answer failed its checks, yet its grade was kept."""
    n = session.query(Verdict).filter_by(claim_id=claim_id).count()
    session.add(Verdict(claim_id=claim_id, version=n, status="needs_review", grade=grade, confidence=0.91, needs_review=True, judged_by="old:model"))
    session.commit()


def test_a_rejected_grade_is_shown_nowhere_and_the_last_good_one_is(tmp_path):
    cid, rival = "CLM-SPHINX-001", "CLM-ORTH-SPHINX"
    with _app(tmp_path) as c:
        good = c.get(f"/api/claims/{cid}").json()
        assert good["last_graded"] == good["latest"]
        engine = make_engine(f"sqlite:///{tmp_path / 'td.db'}")
        with make_session_factory(engine)() as s:
            _reject(s, cid)
        d = c.get(f"/api/claims/{cid}").json()
        assert (d["latest"]["grade"], d["latest"]["status"]) == (None, "needs_review")
        assert d["last_graded"] == good["latest"]
        assert [(h["grade"], h["confidence"]) for h in d["history"]] == [(good["latest"]["grade"], good["latest"]["confidence"]), (None, None)]
        dash = c.get("/api/dashboard").json()
        rows = {r["claim_id"]: r for r in dash["claims"]}
        assert rows[cid]["grade"] is None and rows[cid]["last_graded"] == good["latest"]
        assert rows[rival]["last_graded"]["grade"] == rows[rival]["grade"]
        pair = next(h for h in dash["head_to_head"] if h["alternative"]["claim_id"] == cid)
        assert (pair["alternative"]["grade"], pair["alternative"]["confidence"]) == (None, None)
        card = next(r for r in c.get(f"/api/claims/{rival}").json()["rivals"] if r["claim_id"] == cid)
        assert card["grade"] is None
        row = next(x for x in c.get("/api/claims").json() if x["claim_id"] == cid)
        for x in (card, pair["alternative"], row):
            assert {k: x["last_graded"][k] for k in ("grade", "confidence", "version")} == {k: good["latest"][k] for k in ("grade", "confidence", "version")}
        assert row["latest"]["grade"] is None and pair["orthodox"]["last_graded"]["grade"] == pair["orthodox"]["grade"]
        node = next(n for n in c.get("/api/graph.json").json()["nodes"] if n["id"] == cid)
        assert (node["grade"], node["confidence"]) == (None, None)
        linked = next(x for x in c.get("/api/anomalies/ANOM-SPHINX-WEATHERING").json()["claims"] if x["claim_id"] == cid)
        assert (linked["grade"], linked["confidence"]) == (None, None)
        hits = c.get("/api/search", params={"q": "Great Sphinx rainfall", "groups": "claims"}).json()["groups"][0]["items"]
        assert next(x for x in hits if x["id"] == cid)["meta"]["grade"] is None
        paper = c.get(f"/api/claims/{cid}/dossier.md").text
        assert "**Verdict:** Not graded" in paper and "0.91" not in paper
        assert f"**Last verdict that counts:** Contested, confidence {good['latest']['confidence']:.2f} (version 0" in paper


def test_a_dependency_is_shown_with_the_grade_that_caps(session):
    from app.export import claim_dossier

    edge = session.query(Edge).filter_by(rel="DEPENDS_ON").first()
    grade = session.query(Verdict).filter_by(claim_id=edge.dst).one().grade
    before = claim_dossier(session, edge.src)
    _reject(session, edge.dst, next(g for g in ("established", "contradicted") if g != grade))
    assert claim_dossier(session, edge.src) == before


def test_a_wrong_setting_is_one_plain_line_at_the_start(monkeypatch):
    monkeypatch.setenv("TD_SITES_REFRESH_DAYS", "x")
    monkeypatch.setattr(sys, "argv", ["x"])
    for start in (create_app, seed_db.main, backup.main, verify_sources.main):
        with pytest.raises(SystemExit, match="TD_SITES_REFRESH_DAYS should be a whole number"):
            start()


def test_corrected_atlas_notes_on_the_emerald_tablets(client):
    d = client.get("/api/sites/OBJ-Q125145830").json()
    assert "pseudohistory" not in d["mainstream_reading"]["summary"] and "No original tablets have been shown" in d["mainstream_reading"]["summary"]
    assert any("Carson" in (r["proposed_by"] or "") for r in d["alternative_readings"])


# ---------------------------------------------------------------- the whole upgrade, from the first release to today's set
def test_an_older_archive_is_brought_up_to_date_and_keeps_what_is_the_owners(tmp_path, gold):
    from app.evidence import add_evidence

    first, engine = load_gold(BASELINE_PATH), make_engine(f"sqlite:///{tmp_path / 'td.db'}")
    init_db(engine)
    Session = make_session_factory(engine)
    moved = {kind: [x[key] for x in gold[kind] if x[key] in {y[key] for y in first[kind]} and x != _pick(first[kind], key, x[key])]
             for kind, key in (("sources", "source_id"), ("claims", "claim_id"), ("evidence", "evidence_id"), ("anomalies", "anomaly_id"))}
    assert all(moved.values())
    with Session() as s:
        seed(s, first)
        s.query(GoldSnapshot).delete()
        ledger.update(s, moved["anomalies"][0], {"status_note": "My own note."})
        s.get(Source, moved["sources"][0]).title = "My title"
        cid = moved["claims"][0]
        mine = add_evidence(s, cid, {"source": {"title": "My notebook", "kind": "testimony", "layer": "neutral"}, "stance": "supports",
                                     "evidence_type": "measurement", "summary": "What I measured myself."})
        _reject(s, cid)
    with _app(tmp_path) as c:
        assert c.get(f"/api/claims/{cid}").json()["last_graded"]["version"] == 0
    with Session() as s:
        for kind, model in (("sources", Source), ("claims", Claim), ("evidence", EvidenceItem), ("anomalies", Anomaly)):
            key = model.__mapper__.primary_key[0].name
            for x in gold[kind]:
                row = s.get(model, x[key])
                if x[key] in (moved["anomalies"][0], moved["sources"][0]):
                    continue
                for f in ("title", "authors", "year", "doi", "url", "text", "summary", "stance", "evidence_type", "tier", "status", "status_note"):
                    if f in x:
                        assert getattr(row, f) == x[f], (x[key], f)
        assert (s.get(Anomaly, moved["anomalies"][0]).status_note, s.get(Source, moved["sources"][0]).title) == ("My own note.", "My title")
        assert s.get(EvidenceItem, mine["evidence_id"]).summary == "What I measured myself." and s.get(Source, mine["source_id"]).title == "My notebook"
        v = s.query(Verdict).filter_by(claim_id=cid).order_by(Verdict.version).all()
        assert [(x.version, x.status, x.judged_by) for x in v] == [(0, "graded", "gold:hand-graded"), (1, "needs_review", "old:model")]
        assert v[1].grade == "contradicted"  # history is hidden from the page, never rewritten
