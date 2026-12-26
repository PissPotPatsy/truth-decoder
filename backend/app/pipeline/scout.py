"""Find and assess outside evidence for a claim. Nothing is filed until a person accepts it."""
from app.grades import EVIDENCE_TYPES, KINDS, STANCES, TYPE_TIER
from app.llm import LLMResponseError, make_user
from app.models import Claim, EvidenceItem, Source
from app.pipeline.prompts import DATA_RULE

SCOUT_SYSTEM = DATA_RULE + """
You write search queries that test a claim, with as many for it as against it.
Give 4 short keyword queries (3 to 8 words), using each side's own vocabulary:
- support: evidence for the claim.
- independent: the own work (books, field reports and data) of those who make or develop the claim, independent and
  alternative researchers included.
- challenge: evidence against the claim (replications, critiques, rebuttals, alternative explanations).
- challenge: the own work (books, field reports and data) of those who argue against the claim.
Return JSON: {"queries": [{"query": str, "aim": "support" | "challenge" | "independent"}]}"""
AIMS = ("support", "independent", "challenge")

ASSESS_SYSTEM = DATA_RULE + """
You decide how one source bears on a claim, using ONLY the title, venue, abstract and citation context given.
Do not use outside knowledge about the source or its authors.
- relevant: false if the material given does not address the claim.
- stance: supports | refutes | qualifies | context.
- summary: one or two sentences in your own words on what the source shows about the claim. No quotations.
- evidence_type: what the source offers about this claim, judged from its content, never from who wrote it or where it appeared:
  replicated (independent teams measured the same thing), measurement (a scan, dating, excavation, experiment or field
  observation), analysis (a review, meta-analysis, statistical or archival study of existing data), primary_text
  (a primary text or document), argument (interpretation without new data), testimony (anecdote or unreleased data).
- reason: one sentence explaining the stance.
Return JSON: {"relevant": bool, "stance": str, "summary": str, "evidence_type": str, "reason": str}"""


def search_queries(llm, claim) -> list[dict]:
    try:
        out = llm.json("scout", SCOUT_SYSTEM, make_user({"claim": {"text": claim.text, "claim_type": claim.claim_type}}))
    except LLMResponseError:
        out = {}
    queries = []
    for q in out.get("queries") or []:
        if isinstance(q, dict) and str(q.get("query", "")).strip():
            queries.append({"query": str(q["query"]).strip()[:160], "aim": q.get("aim") if q.get("aim") in AIMS else "support"})
    words = claim.text.split()
    who = claim.originator if claim.originator and "mainstream" not in claim.originator.lower() else ""
    queries += [{"query": " ".join(words[:10]), "aim": "support"},  # used only where the model gave too few
                {"query": (f"{who} " if who else "") + " ".join(words[:6]), "aim": "independent"},
                {"query": " ".join(words[:8]) + " critique", "aim": "challenge"},
                {"query": " ".join(words[:8]) + " alternative explanation", "aim": "challenge"}]
    support, independent, challenge = (list({q["query"]: q for q in queries if q["aim"] == a}.values()) for a in AIMS)
    return [support[0], challenge[0], independent[0], challenge[1]]  # two for, two against


def _on_file(session, claim_id) -> set[str]:
    rows = session.query(Source.doi).join(EvidenceItem, EvidenceItem.source_id == Source.source_id).filter(EvidenceItem.claim_id == claim_id)
    return {d.lower() for (d,) in rows if d}


def scout(session, claim_id: str, llm, scholarly, per_query: int = 6) -> dict:
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise KeyError(f"No claim with id {claim_id}.")
    queries = search_queries(llm, claim)
    have = _on_file(session, claim_id)
    seen, candidates, services, notes = set(), [], [], []

    def take(found, aim):
        for c in found:
            key = (c["doi"] or c["candidate_id"]).lower()
            if key in seen:
                continue
            seen.add(key)
            candidates.append(c | {"aim": aim, "on_file": bool(c["doi"] and c["doi"].lower() in have)})

    for q in queries:
        found = scholarly.search(q["query"], per_page=per_query)
        services.append(found["service"])
        take(found["candidates"], q["aim"])
    for q in queries[2:]:  # the two sides' own work, where books matter most
        try:
            take(scholarly.books(q["query"], limit=5), q["aim"])
            services.append("Open Library")
        except Exception as exc:  # a book search failing shouldn't sink the whole scout
            if not notes:
                notes.append(f"Book search unavailable: {exc}")
    service = "OpenAlex" if "OpenAlex" in services else "Crossref"
    if "Open Library" in services:
        service += " and Open Library"
    return {"queries": queries, "candidates": candidates, "service": service, "notes": notes}


def mark_on_file(session, claim_id, candidates):
    have = _on_file(session, claim_id)
    return [c | {"on_file": bool(c.get("doi") and c["doi"].lower() in have)} for c in candidates]


def _valid(out) -> list[str]:
    errs = []
    if out.get("stance") not in STANCES:
        errs.append(f"stance must be one of {', '.join(STANCES)}")
    s = str(out.get("summary", "")).strip()
    if not 10 <= len(s) <= 600:
        errs.append("summary must be one or two sentences")
    if not isinstance(out.get("relevant"), bool):
        errs.append("relevant must be true or false")
    if out.get("evidence_type") not in list(EVIDENCE_TYPES):
        errs.append(f"evidence_type must be one of {', '.join(EVIDENCE_TYPES)}")
    return errs


def assess(session, claim_id: str, candidate: dict, llm) -> dict:
    from app.pipeline.adjudicate import _call_validated  # shared validate-and-retry helper

    claim = session.get(Claim, claim_id)
    if claim is None:
        raise KeyError(f"No claim with id {claim_id}.")
    payload = {"claim": {"text": claim.text, "claim_type": claim.claim_type},
               "source": {k: candidate.get(k) for k in ("title", "venue", "year", "abstract", "context")}}
    out, errors = _call_validated(llm, "assess", ASSESS_SYSTEM, payload, _valid)
    if errors:
        raise LLMResponseError("The model's assessment wasn't usable: " + "; ".join(errors))

    notes = []
    kind = candidate.get("kind") if candidate.get("kind") in KINDS else "peer_review"
    etype = out["evidence_type"]
    tier = TYPE_TIER[etype]
    if candidate.get("is_retracted"):
        tier = 6
        notes.append("This work has been retracted. Treat it as tier 6 and don't let it carry the verdict.")
    if candidate.get("retraction_checked") is False:
        notes.append("Its retraction status wasn't checked. Run Check sources after adding it.")
    if not candidate.get("abstract") and not candidate.get("context"):
        notes.append("Only the title was available, so read the source before relying on this assessment.")
    if not out["relevant"]:
        notes.append("The model judged this source not relevant to the claim.")
    stance = out["stance"]
    layer = "advocate" if stance == "supports" else "counter" if stance == "refutes" else "neutral"
    return {"relevant": out["relevant"], "stance": stance, "tier": tier, "evidence_type": etype, "summary": str(out["summary"]).strip(),
            "reason": str(out.get("reason", "")).strip(), "layer": layer, "kind": kind, "notes": notes}
