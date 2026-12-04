"""The anomaly ledger and the gold-set sync for existing databases."""
from app import anomalies as ledger
from app.models import Anomaly, Claim, EvidenceItem, Verdict
from app.seed import seed, sync_gold
from tests.test_api import _client


def test_gold_anomalies_load_with_every_status_in_use(session, gold):
    rows = ledger.list_anomalies(session)
    assert len(rows) == len(gold["anomalies"])
    used = {r["status"] for r in rows}
    assert {"open", "disputed_observation", "overturned_consensus", "partially_explained"} <= used
    # Times the consensus lost are kept on the ledger.
    assert {r["anomaly_id"] for r in rows if r["status"] == "overturned_consensus"} >= {"ANOM-GOBEKLI-AGE", "ANOM-MONTE-VERDE", "ANOM-SEAFLOOR"}


def test_anomaly_detail_links_claims_and_runs_the_sky_check(tmp_path):
    with _client(tmp_path) as c:
        d = c.get("/api/anomalies/ANOM-PYRAMID-SHAFTS").json()
        assert d["sources"] and d["computed"][0]["kind"] == "alignment"
        rows = d["computed"][0]["result"]["rows"]
        assert [r["star"] for r in rows] == ["Alnitak", "Sirius", "Thuban", "Kochab"]
        sphinx = c.get("/api/anomalies/ANOM-SPHINX-WEATHERING").json()
        assert {x["stance"] for x in sphinx["claims"]} == {"alternative", "orthodox"}
        assert c.get("/api/anomalies/NOPE").status_code == 404


def test_log_and_update_an_anomaly(tmp_path):
    with _client(tmp_path) as c:
        r = c.post("/api/anomalies", json={"title": "Lunar standstill alignments at Callanish",
                                           "observation": "The stone avenue appears to frame the major lunar standstill.",
                                           "status": "open", "claim_ids": []})
        assert r.status_code == 201
        aid = r.json()["anomaly_id"]
        assert aid.startswith("ANOM-LUNAR")
        u = c.patch(f"/api/anomalies/{aid}", json={"status": "partially_explained", "note": "Survey found two of five sightlines fit."}).json()
        assert u["status"] == "partially_explained" and len(u["history"]) == 2
        assert c.patch(f"/api/anomalies/{aid}", json={"status": "solved"}).status_code == 422
        assert c.post("/api/anomalies", json={"title": "Bad link", "observation": "Links to a claim that does not exist.",
                                              "claim_ids": ["CLM-NOPE"]}).status_code == 422
        assert c.post("/api/anomalies", json={"title": "x", "observation": "too short"}).status_code == 422
        listing = c.get("/api/anomalies?status=partially_explained").json()
        assert aid in [a["anomaly_id"] for a in listing["anomalies"]]


def test_sync_brings_an_old_database_up_to_date_without_touching_your_work(session, gold):
    # Simulate an older install: drop a gold claim, an anomaly and an evidence type; add a model verdict.
    session.query(Verdict).filter_by(claim_id="CLM-ORTH-DMT").delete()
    session.query(EvidenceItem).filter_by(claim_id="CLM-ORTH-DMT").delete()
    session.query(Claim).filter_by(claim_id="CLM-ORTH-DMT").delete()
    session.query(Anomaly).filter_by(anomaly_id="ANOM-SEAFLOOR").delete()
    ev = session.query(EvidenceItem).filter_by(claim_id="CLM-SPHINX-001").first()
    ev.evidence_type, ev.tier = None, 1
    v0 = session.query(Verdict).filter_by(claim_id="CLM-SPHINX-001", version=0).one()
    v0.grade, v0.confidence = "unsupported", 0.8
    session.add(Verdict(claim_id="CLM-SPHINX-001", version=1, status="graded", grade="speculative", confidence=0.6, judged_by="fake:x"))
    session.commit()

    out = seed(session, gold)
    assert out["skipped"]
    synced = out["synced"]
    assert synced["claims"] == 1 and synced["anomalies"] == 1 and synced["regraded"] == 1 and synced["updated"] >= 1
    assert session.get(Claim, "CLM-ORTH-DMT") is not None
    assert session.query(Verdict).filter_by(claim_id="CLM-SPHINX-001", version=0).one().grade == "plausible_contested"
    assert session.query(Verdict).filter_by(claim_id="CLM-SPHINX-001", version=1).one().grade == "speculative"
    assert session.get(EvidenceItem, ev.evidence_id).evidence_type is not None
    assert sync_gold(session, gold) == {k: 0 for k in synced}  # a second run changes nothing
