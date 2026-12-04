"""Level 4: advocate and critic argue from retrieved evidence; a judge grades; rules cap and calibrate."""
from sqlalchemy import func

from app.grades import GRADES, SUPPORT_RANK, propagate
from app.llm import LLMResponseError, make_user
from app.models import Claim, Verdict
from app.pipeline.confidence import apply_adjustment, rubric_confidence
from app.pipeline.jury import aggregate
from app.pipeline.prompts import ADVOCATE_SYSTEM, CRITIC_SYSTEM, JUDGE_SYSTEM
from app.pipeline.retrieve import retrieve
from app.pipeline.trace import trace_claim
from app.pipeline.validate import check_quotes, validate_argument, validate_judge


def verdict_to_dict(v: Verdict) -> dict:
    return {"claim_id": v.claim_id, "version": v.version, "status": v.status, "grade": v.grade,
            "confidence": v.confidence, "rationale": v.rationale or [], "would_change_if": v.would_change_if,
            "open_questions": v.open_questions or [], "cited_evidence": v.cited_evidence or [],
            "advocate": v.advocate or [], "critic": v.critic or [], "stances": v.stances or {},
            "notes": v.notes or [], "jury": v.jury or [], "needs_review": v.needs_review, "judged_by": v.judged_by,
            "judged_at": v.judged_at.isoformat() if v.judged_at else None}


def _store(session, claim_id: str, **fields) -> dict:
    last = session.query(func.max(Verdict.version)).filter(Verdict.claim_id == claim_id).scalar()
    v = Verdict(claim_id=claim_id, version=0 if last is None else last + 1, **fields)
    session.add(v)
    session.commit()
    return verdict_to_dict(v)


def _call_validated(llm, role, system, payload, validator, call=None):
    """Call a model, validate, and retry once with the errors spelled out.
    `call(system, user)` overrides how the model is reached (used for jurors)."""
    call = call or (lambda s, u: llm.json(role, s, u))
    user = make_user(payload)
    errors = []
    out = {}
    for attempt in range(2):
        try:
            out = call(system, user)
        except LLMResponseError as exc:
            out, errors = {}, [str(exc)]
        else:
            errors = validator(out)
        if not errors:
            return out, []
        user = make_user(payload, "Your previous answer failed validation:\n- " + "\n- ".join(errors) + "\nReturn corrected JSON.")
    return out, errors


def _argue(llm, role, system, payload, allowed, notes):
    out, errors = _call_validated(llm, role, system, payload, lambda o: validate_argument(o.get("argument", []), allowed))
    argument = out.get("argument", []) if isinstance(out.get("argument"), list) else []
    if errors:
        notes.append(f"{role} output still failed validation after a retry; invalid sentences were dropped.")
        argument = [a for a in argument if isinstance(a, dict) and not validate_argument([a], allowed)]
    return argument


def _evidence_table(items):
    return [{"id": i["id"], "kind": i["kind"], "stance": i["stance"], "tier": i["tier"], "summary": i["summary"],
             "source": i["source_title"], "year": i["year"], "layer": i["layer"],
             "needs_verification": i["needs_verification"]} for i in items]


def adjudicate(session, claim_id: str, llm, embedder, settings) -> dict:
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise KeyError(claim_id)

    if claim.claim_type == "metaphysical":
        return _store(session, claim_id, status="graded", grade="untestable", confidence=None,
                      rationale=[{"sentence": "Metaphysical claim; recorded, not graded.", "cites": []}],
                      judged_by="rule:metaphysical")

    trace = trace_claim(session, claim_id)
    if trace.killed:
        return _store(session, claim_id, status="graded", grade="fabricated_provenance",
                      confidence=rubric_confidence("fabricated_provenance", [], killed=True),
                      rationale=[{"sentence": f"Derived from a source whose claimed origin is false. {trace.kill_reason}",
                                  "cites": trace.kill_evidence}],
                      cited_evidence=trace.kill_evidence, judged_by="rule:provenance-kill-switch",
                      would_change_if="Independent evidence that does not rely on the discredited source.")

    items = retrieve(session, claim, embedder, settings.k_per_layer, settings.retrieval_min_score)
    if not items:
        return _store(session, claim_id, status="needs_evidence", grade=None, confidence=None,
                      notes=["No evidence was retrieved. Add sources for this claim before grading it."],
                      judged_by="rule:no-evidence")

    allowed = {i["id"] for i in items}
    by_id = {i["id"]: i for i in items}
    corpus = [i["summary"] for i in items]
    claim_payload = {"text": claim.text, "claim_type": claim.claim_type}
    table = _evidence_table(items)
    notes: list[str] = []

    advocate = _argue(llm, "advocate", ADVOCATE_SYSTEM, {"claim": claim_payload, "evidence": table}, allowed, notes)
    critic = _argue(llm, "critic", CRITIC_SYSTEM, {"claim": claim_payload, "evidence": table}, allowed, notes)

    judge_payload = {"claim": claim_payload, "evidence": table, "advocate": advocate, "critic": critic,
                     "dependencies": trace.dependencies, "scale": GRADES}
    judge_check = lambda o: validate_judge(o, allowed, claim.claim_type) + check_quotes(o.get("rationale") or [], corpus)  # noqa: E731
    jury_record, jury_notes, judged_by = [], [], getattr(llm, "name_for", lambda r: "model")("judge")
    agreement = None
    jurors = llm.jurors() if hasattr(llm, "jurors") else []
    if len(jurors) >= 2:
        votes = []
        for juror in jurors:
            out, errs = _call_validated(llm, "judge", JUDGE_SYSTEM, judge_payload, judge_check,
                                        call=lambda s, u, j=juror: llm.json_as(j, s, u))
            jury_record.append({"juror": juror, "grade": out.get("grade") if not errs else None, "valid": not errs,
                                "confidence_adjustment": out.get("confidence_adjustment", 0) if not errs else None})
            if not errs:
                votes.append((juror, out))
        if len(votes) >= 2:
            decision = aggregate(votes)
            judge, errors = dict(decision["out"]), []
            judge["grade"] = decision["grade"]
            adjs = [float(o.get("confidence_adjustment") or 0) for _, o in votes]
            judge["confidence_adjustment"] = sum(adjs) / len(adjs)
            judge["open_questions"] = list(dict.fromkeys(q for _, o in votes for q in (o.get("open_questions") or []) if q))[:5]
            agreement = decision["agreement"]
            judged_by = "jury:" + ",".join(jurors)
            jury_notes.append(f"Jury of {len(jurors)}: {round(agreement * len(jurors))} agreed on {decision['grade']}.")
        else:
            jury_notes.append(f"The jury fell short: only {len(votes)} of {len(jurors)} jurors gave a usable verdict, so the single judge decided.")
    if agreement is None:
        judge, errors = _call_validated(llm, "judge", JUDGE_SYSTEM, judge_payload, judge_check)
    notes.extend(jury_notes)

    grade = judge.get("grade") if judge.get("grade") in GRADES else None
    rationale = [r for r in (judge.get("rationale") or []) if isinstance(r, dict)]
    stances = {k: v for k, v in (judge.get("stances") or {}).items() if k in allowed} if isinstance(judge.get("stances"), dict) else {}
    if errors:
        notes.append("Judge output failed validation after a retry: " + "; ".join(errors))

    if grade:
        capped = propagate(grade, [d["grade"] for d in trace.dependencies if d["grade"]])
        if capped != grade:
            weak = [d["claim_id"] for d in trace.dependencies if d["grade"] and SUPPORT_RANK.get(d["grade"], 9) <= SUPPORT_RANK[capped]]
            notes.append(f"Grade capped from {grade} to {capped} because it depends on {', '.join(weak)}.")
            grade = capped

    confidence = apply_adjustment(rubric_confidence(grade, items, dep_weak=trace.dep_weak, stances=stances),
                                  judge.get("confidence_adjustment", 0))
    if agreement is not None and confidence is not None and agreement < 1:
        confidence = round(max(0.3, confidence - 0.15 * (1 - agreement)), 2)
    if judge.get("adjustment_reason") and judge.get("confidence_adjustment"):
        notes.append(f"Judge adjustment: {judge['adjustment_reason']}")

    def strong(arg, stance):
        return any(by_id[c]["tier"] <= 2 and stances.get(c, by_id[c]["stance"]) == stance
                   for a in arg for c in a.get("cites", []) if c in by_id)

    reasons = []
    if confidence is not None and confidence < settings.review_threshold:
        reasons.append(f"Confidence {confidence} is below {settings.review_threshold}.")
    if agreement is not None and agreement < 2 / 3:
        votes_text = ", ".join(f"{r['juror']} said {r['grade']}" for r in jury_record if r["grade"])
        reasons.append(f"Jurors disagreed: {votes_text}.")
    if strong(advocate, "supports") and strong(critic, "refutes"):
        reasons.append("Advocate and critic both cite tier 1-2 evidence; specialists may genuinely disagree.")
    notes.extend(reasons)

    cited = sorted({c for r in rationale for c in r.get("cites", []) if c in allowed})
    return _store(session, claim_id, status="needs_review" if errors else "graded", grade=grade,
                  confidence=confidence, rationale=rationale, would_change_if=str(judge.get("would_change_if", "")),
                  open_questions=[str(q) for q in judge.get("open_questions", []) if q],
                  cited_evidence=cited, advocate=advocate, critic=critic, stances=stances, notes=notes,
                  needs_review=bool(reasons or errors), judged_by=judged_by, jury=jury_record)
