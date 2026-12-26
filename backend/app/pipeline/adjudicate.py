"""Level 4: advocate and critic argue from retrieved evidence; a judge grades; rules cap and calibrate."""
import threading

from sqlalchemy import func

from app.grades import GRADES, SUPPORT_RANK, propagate
from app.llm import LLMResponseError, LLMStopped, LLMUnavailable, make_user
from app.models import Claim, Verdict
from app.pipeline.confidence import apply_adjustment, rubric_confidence
from app.pipeline.jury import aggregate
from app.pipeline.prompts import ADVOCATE_SYSTEM, CRITIC_SYSTEM, JUDGE_SYSTEM
from app.pipeline.retrieve import retrieve
from app.pipeline.trace import trace_claim
from app.pipeline.validate import check_quotes, validate_argument, validate_judge


NO_EVIDENCE = ("Nothing on file bears on this claim yet, for or against. That is not a verdict against it. "
               "Add sources, starting with the work of those who make the claim, then grade it.")


def verdict_to_dict(v: Verdict) -> dict:
    rejected = v.status == "needs_review"  # older versions stored the grade of an answer that failed its checks
    return {"claim_id": v.claim_id, "version": v.version, "status": v.status, "grade": None if rejected else v.grade,
            "confidence": None if rejected else v.confidence, "rationale": v.rationale or [], "would_change_if": v.would_change_if,
            "open_questions": v.open_questions or [], "cited_evidence": v.cited_evidence or [],
            "advocate": v.advocate or [], "critic": v.critic or [], "stances": v.stances or {},
            "notes": v.notes or [], "jury": v.jury or [], "needs_review": v.needs_review, "judged_by": v.judged_by,
            "judged_at": v.judged_at.isoformat() if v.judged_at else None}


_next_version = threading.Lock()  # around read-then-insert only, never around a model call


def _store(session, claim_id: str, **fields) -> dict:
    with _next_version:
        last = session.query(func.max(Verdict.version)).filter(Verdict.claim_id == claim_id).scalar()
        v = Verdict(claim_id=claim_id, version=0 if last is None else last + 1, **fields)
        session.add(v)
        session.commit()
    return verdict_to_dict(v)


def _call_validated(llm, role, system, payload, validator, call=None):
    """Call a model, validate, and retry once with the errors spelled out (inside the payload: they can hold model text).
    `call(system, user)` overrides how the model is reached (used for jurors)."""
    call = call or (lambda s, u: llm.json(role, s, u))
    user = make_user(payload)
    errors = []
    out = {}
    for attempt in range(2):
        try:
            out = call(system, user)
        except LLMStopped as exc:
            return {}, [str(exc)]
        except LLMResponseError as exc:
            out, errors = {}, [str(exc)]
        else:
            if isinstance(out, dict):
                errors = validator(out)
            else:
                out, errors = {}, ["the answer must be one JSON object"]
        if not errors:
            return out, []
        errors = [e[:300] for e in errors]
        user = make_user(payload | {"previous_errors": errors},
                         "Your previous answer failed validation. The reasons are in previous_errors. Return corrected JSON.")
    return out, errors


def _argue(llm, role, system, payload, check, notes):
    out, errors = _call_validated(llm, role, system, payload,
                                  lambda o: check(o.get("argument")) if o.get("argument") else ["argument is empty; state your side's case"])
    argument = out.get("argument") if isinstance(out.get("argument"), list) else []
    if errors:
        notes.append(f"{role} output still failed validation after a retry; invalid sentences were dropped.")
        argument = [a for a in argument if not check([a])]
    return argument


def _disagreement(grade, items) -> str | None:
    """Why the grade doesn't fit the stances on file, if it doesn't. A reason to look again, never to change the grade."""
    sup = [i["tier"] for i in items if i["stance"] == "supports"]
    ref = [i["tier"] for i in items if i["stance"] == "refutes"]
    if grade in ("established", "documented") and not sup:
        return f"Graded {grade}, but there is no evidence that supports the claim on file."
    if grade == "contradicted" and not ref:
        return "Graded contradicted, but there is no evidence against the claim on file."
    if grade == "unsupported" and not ref and not sup:
        return "Graded unsupported, but nothing on file speaks for or against the claim."
    if grade == "unsupported" and not ref and sup and min(sup) <= 2:
        return "Graded unsupported, but strong evidence supports the claim and there is none against it on file."
    own, other = (sup, ref) if grade in ("established", "documented") else (ref, sup)
    if grade in ("established", "documented", "contradicted", "unsupported") and own and other and min(other) < min(own):
        return f"Graded {grade}, but the strongest evidence on file points the other way."
    return None


def _questions(judge) -> list[str]:
    asked = judge.get("open_questions")
    asked = [asked] if isinstance(asked, str) else asked
    return [str(q) for q in asked if q] if isinstance(asked, list) else []


def _evidence_table(items):
    return [{"id": i["id"], "kind": i["kind"], "stance": i["stance"], "tier": i["tier"], "summary": i["summary"],
             "source": i["source_title"], "year": i["year"],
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
                      would_change_if="Independent, replicated evidence (tier 1) that does not rely on the discredited source.")

    items = retrieve(session, claim, embedder, settings.k_per_layer, settings.retrieval_min_score, settings.match_threshold)
    if not items:
        return _store(session, claim_id, status="needs_evidence", grade=None, confidence=None,
                      notes=[NO_EVIDENCE],
                      judged_by="rule:no-evidence")

    allowed = {i["id"] for i in items}
    by_id = {i["id"]: i for i in items}
    corpus = {i["id"]: f"{i['source_title']}: {i['summary']}" for i in items}
    claim_payload = {"text": claim.text, "claim_type": claim.claim_type}
    table = _evidence_table(items)
    notes: list[str] = []
    if trace.lifted_by:
        notes.append(f"The claimed origin of {trace.provenance_findings[0]['source']} is false, but independent replicated evidence "
                     "supports the claim, so it was judged on its evidence.")

    def check(sentences):
        return validate_argument(sentences, allowed) + check_quotes(sentences, corpus, shared=(claim.text,))

    advocate = _argue(llm, "advocate", ADVOCATE_SYSTEM, {"claim": claim_payload, "evidence": table}, check, notes)
    critic = _argue(llm, "critic", CRITIC_SYSTEM, {"claim": claim_payload, "evidence": table}, check, notes)

    judge_payload = {"claim": claim_payload, "evidence": table, "advocate": advocate, "critic": critic,
                     "dependencies": trace.dependencies, "scale": GRADES}
    if trace.provenance_findings:
        judge_payload["provenance"] = trace.provenance_findings

    def judge_check(o):
        errors = validate_judge(o, allowed, claim.claim_type) + check_quotes(o.get("rationale"), corpus, shared=(claim.text,))
        if errors:
            return errors
        said = o.get("stances") or {}
        return [f"the rationale cites {c}, so say in stances how it bears on this claim" for c in
                sorted({c for r in o["rationale"] for c in r["cites"]})
                if by_id[c]["kind"] == "chunk" and said.get(c, "unassessed") == "unassessed"]

    jury_record, jury_notes, judged_by = [], [], getattr(llm, "name_for", lambda r: "model")("judge")
    agreement = None
    jurors = llm.jurors() if hasattr(llm, "jurors") else []
    if len(jurors) >= 2:
        votes = []
        for juror in jurors:
            try:
                out, errs = _call_validated(llm, "judge", JUDGE_SYSTEM, judge_payload, judge_check,
                                            call=lambda s, u, j=juror: llm.json_as(j, s, u))
            except LLMUnavailable as exc:
                jury_record.append({"juror": juror, "grade": None, "valid": False, "confidence_adjustment": None, "error": str(exc)[:300]})
                continue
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
            judge["open_questions"] = list(dict.fromkeys(q for _, o in votes for q in _questions(o)))[:5]
            agreement = decision["agreement"]
            judged_by = "jury:" + ",".join(jurors)
            jury_notes.append(f"Jury of {len(jurors)}: {round(agreement * len(votes))} of {len(votes)} votes agreed on {decision['grade']}.")
        else:
            jury_notes.append(f"The jury fell short: only {len(votes)} of {len(jurors)} jurors gave a usable verdict, so the single judge decided.")
    if agreement is None:
        judge, errors = _call_validated(llm, "judge", JUDGE_SYSTEM, judge_payload, judge_check)
    notes.extend(jury_notes)

    grade = judge.get("grade") if judge.get("grade") in GRADES else None
    if errors:
        # Keep only what can be checked. The grade goes in the notes and counts nowhere, for this claim or its dependants.
        notes.append("Judge output failed validation after a retry: " + "; ".join(errors))
        if grade:
            notes.append(f"The rejected answer graded the claim {grade}. That grade was not used.")
        rationale = [r for r in judge.get("rationale") or [] if not check([r])] if isinstance(judge.get("rationale"), list) else []
        return _store(session, claim_id, status="needs_review", grade=None, confidence=None, rationale=rationale,
                      cited_evidence=sorted({c for r in rationale for c in r["cites"]}), advocate=advocate, critic=critic,
                      notes=notes, needs_review=True, judged_by=judged_by, jury=jury_record)

    rationale = judge["rationale"]
    # The judge says how a chunk gathered for another claim bears on this one. Evidence a person filed keeps its stance.
    stances = {k: "irrelevant" if v == "context" else v for k, v in (judge.get("stances") or {}).items()
               if by_id[k]["kind"] == "chunk" and v != "unassessed"}
    weighed = [i | {"stance": stances.get(i["id"], i["stance"])} for i in items]
    cited = {c for r in rationale for c in r["cites"]}
    if grade != "untestable" and not any(i["stance"] in ("supports", "refutes", "qualifies") for i in weighed):
        return _store(session, claim_id, status="needs_evidence", grade=None, confidence=None, advocate=advocate, critic=critic,
                      stances=stances, notes=notes + [NO_EVIDENCE],
                      judged_by=judged_by, jury=jury_record)
    mismatch = _disagreement(grade, weighed)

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

    reasons = [mismatch] if mismatch else []
    for role, argument in (("advocate", advocate), ("critic", critic)):
        if not argument:
            reasons.append(f"The {role} gave no usable argument, so the judge heard only one side.")
    if confidence is not None and confidence < settings.review_threshold:
        reasons.append(f"Confidence {confidence} is below {settings.review_threshold}.")
    if agreement is not None and agreement < 2 / 3:
        votes_text = ", ".join(f"{r['juror']} said {r['grade']}" for r in jury_record if r["grade"])
        reasons.append(f"Jurors disagreed: {votes_text}.")
    if strong(advocate, "supports") and strong(critic, "refutes"):
        reasons.append("Advocate and critic both cite tier 1-2 evidence, so the question may be open.")
    notes.extend(reasons)

    return _store(session, claim_id, status="graded", grade=grade,
                  confidence=confidence, rationale=rationale, would_change_if=str(judge.get("would_change_if") or ""),
                  open_questions=_questions(judge), cited_evidence=sorted(cited), advocate=advocate, critic=critic, stances=stances, notes=notes,
                  needs_review=bool(reasons), judged_by=judged_by, jury=jury_record)
