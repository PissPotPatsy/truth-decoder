"""Loop 3: checking stored sources against OpenAlex."""
import httpx
import pytest

from app.config import Settings
from app.models import EvidenceItem, Source
from app.scholarly import Scholarly
from app.verify import verify_sources
from app.main import GOLD_PATH
from app.seed import load_gold


def oa(title, year, doi, retracted=False):
    return {"id": "https://openalex.org/W1", "doi": f"https://doi.org/{doi}", "display_name": title, "publication_year": year,
            "type": "article", "cited_by_count": 10, "is_retracted": retracted, "primary_location": {"source": {"type": "journal"}}}


def handler(req: httpx.Request):
    u = str(req.url).lower()
    if "doi:10.1016/j.earscirev.2023.104502" in u:
        return httpx.Response(200, json=oa("Comprehensive refutation of the Younger Dryas Impact Hypothesis (YDIH)", 2023, "10.1016/j.earscirev.2023.104502"))
    if "doi:10.1073/pnas.0706977104" in u:
        return httpx.Response(200, json=oa("Seasonal variation in coral growth rates", 2007, "10.1073/pnas.0706977104"))
    if "doi:10.1037/a0021524" in u:
        return httpx.Response(200, json=oa("Feeling the future: Experimental evidence for anomalous retroactive influences on cognition and affect", 2011, "10.1037/a0021524", retracted=True))
    if "/works/doi:" in u:
        return httpx.Response(404, json={})
    if "search=resolving" in u:
        return httpx.Response(200, json={"results": [oa("Resolving the Richat enigma: Doming and hydrothermal karstification above an alkaline complex", 2005, "10.1130/G21542.1")]})
    if "/works" in u:
        return httpx.Response(200, json={"results": []})
    return httpx.Response(404)


@pytest.fixture
def scholarly():
    return Scholarly(Settings.from_env(), http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_matching_doi_is_confirmed(session, scholarly):
    session.get(Source, "S-holliday-2023").needs_verification = True
    report = verify_sources(session, scholarly, source_ids=["S-holliday-2023"])
    src = session.get(Source, "S-holliday-2023")
    assert report["confirmed"] == 1 and src.needs_verification is False and src.verified_at is not None


def test_doi_pointing_elsewhere_is_flagged(session, scholarly):
    report = verify_sources(session, scholarly, source_ids=["S-firestone-2007"])
    src = session.get(Source, "S-firestone-2007")
    assert report["mismatched"] == 1 and src.needs_verification is True and "different work" in src.verify_note


def test_retraction_downgrades_evidence(session, scholarly):
    report = verify_sources(session, scholarly, source_ids=["S-bem-2011"])
    ev = session.get(EvidenceItem, "EV-precog-bem")
    assert report["retracted"] == 1 and session.get(Source, "S-bem-2011").is_retracted is True
    assert ev.tier == 6 and ev.checks.get("retracted") is True


def test_missing_doi_gets_a_suggestion_not_a_change(session, scholarly):
    session.get(Source, "S-matton-2005").doi = None  # pretend the DOI is still unknown
    report = verify_sources(session, scholarly, source_ids=["S-matton-2005"])
    src = session.get(Source, "S-matton-2005")
    assert report["suggested"] == 1 and src.doi is None
    assert src.external_ids["suggested_doi"] == "10.1130/G21542.1"


def test_full_run_reports_every_source(session, scholarly):
    report = verify_sources(session, scholarly)
    n = len(load_gold(GOLD_PATH)["sources"])
    assert report["checked"] == n
    assert sum(report[k] for k in ("confirmed", "mismatched", "retracted", "suggested", "not_found", "skipped")) == n


def test_verify_endpoint_runs_and_updates_dashboard(tmp_path, scholarly):
    from fastapi.testclient import TestClient

    from app.embed import HashEmbedder
    from app.llm import FakeLLM
    from app.main import create_app

    s = Settings.from_env(overrides={"database_url": f"sqlite:///{tmp_path / 'td.db'}", "llm_mode": "fake"})
    with TestClient(create_app(settings=s, llm=FakeLLM(), embedder=HashEmbedder(), scholarly=scholarly)) as c:
        before = c.get("/api/dashboard").json()["totals"]
        r = c.post("/api/sources/verify").json()
        after = c.get("/api/dashboard").json()["totals"]
        assert r["retracted"] == 1 and after["retracted"] == before["retracted"] + 1


def test_short_unrelated_title_is_not_a_match():
    from app.verify import title_match

    # Regression: a one-word dictionary entry matched "Eyeing the Richat Structure" perfectly.
    assert title_match("structure", "Eyeing the Richat Structure") < 0.5
    assert title_match("Comprehensive refutation of the Younger Dryas Impact Hypothesis (YDIH)",
                       "Comprehensive refutation of the Younger Dryas Impact Hypothesis (YDIH) (Earth-Science Reviews 247:104502)") >= 0.9


def test_dropped_subtitle_still_matches():
    from app.verify import title_match

    # Regression from the live run: OpenAlex stores Strassman 1994 without its subtitle.
    assert title_match("Dose-Response Study of N,N-Dimethyltryptamine in Humans",
                       "Dose-response study of N,N-dimethyltryptamine in humans. I. Neuroendocrine, autonomic, and cardiovascular effects") >= 0.7
    assert title_match("structure", "Eyeing the Richat Structure") < 0.5


def test_a_retraction_notice_is_not_itself_retracted(session):
    # Regression from the live run: notices are titled "RETRACTED: ..." and OpenAlex flags them.
    def h(req):
        return httpx.Response(200, json=oa("RETRACTED: Biondi, F.; Malanga, C. Synthetic Aperture Radar Doppler Tomography", 2026, "10.3390/rs18162679", retracted=True))
    sch = Scholarly(Settings.from_env(), http=httpx.Client(transport=httpx.MockTransport(h)))
    report = verify_sources(session, sch, source_ids=["S-biondi-retraction"])
    assert report["retracted"] == 0 and report["confirmed"] == 1
    assert session.get(EvidenceItem, "EV-sar-retraction").tier == 4


def test_a_title_without_its_subtitle_still_matches():
    from app.verify import title_match
    stored = "Experiments in Egyptian Archaeology: Stoneworking Technology in Ancient Egypt (2nd edition; first published 2003)"
    assert title_match("Experiments in Egyptian Archaeology", stored) >= 0.8
    assert title_match("Egyptian Archaeology", stored) < 0.8  # a fragment of the main title isn't enough
