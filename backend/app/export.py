"""Markdown dossiers: one claim, or the whole archive."""
from datetime import date

from app.models import Claim, Edge, EvidenceItem, Source, Verdict
from app.pipeline.trace import latest_graded
from app.rivals import rivals, shown_grade

GRADE_NAMES = {"documented": "Documented", "established": "Established", "plausible_contested": "Contested",
               "speculative": "Speculative", "unsupported": "Unsupported", "contradicted": "Contradicted",
               "fabricated_provenance": "Fabricated source", "untestable": "Untestable", None: "Not graded"}
STANCE_TITLES = [("supports", "Evidence for"), ("refutes", "Evidence against"), ("qualifies", "Evidence that qualifies it"),
                 ("context", "Context")]


def _ref(src: Source) -> str:
    authors = ", ".join(src.authors or []) or "Unknown author"
    year = f" ({src.year})" if src.year and src.year > 0 else ""
    link = f" https://doi.org/{src.doi}" if src.doi else (f" {src.url}" if src.url else "")
    flags = " *Detail to verify.*" if src.needs_verification else ""
    flags += " **Retracted.**" if src.is_retracted else ""
    return f"{authors}{year}. {src.title}.{link}{flags}"


def claim_dossier(session, claim_id: str, level: int = 1) -> str:
    c = session.get(Claim, claim_id)
    if c is None:
        raise KeyError(claim_id)
    h = "#" * level
    v = session.query(Verdict).filter_by(claim_id=claim_id).order_by(Verdict.version.desc()).first()
    rows = (session.query(EvidenceItem, Source).join(Source, EvidenceItem.source_id == Source.source_id)
            .filter(EvidenceItem.claim_id == claim_id).order_by(EvidenceItem.tier).all())
    refs: dict[str, int] = {}
    ref_rows: list[Source] = []

    def num(src: Source) -> int:
        if src.source_id not in refs:
            refs[src.source_id] = len(refs) + 1
            ref_rows.append(src)
        return refs[src.source_id]

    ev_src = {ev.evidence_id: src for ev, src in rows}
    for ev_id in (v.cited_evidence if v else []) or []:
        ev = session.get(EvidenceItem, ev_id)
        if ev and ev.evidence_id not in ev_src:
            ev_src[ev.evidence_id] = session.get(Source, ev.source_id)

    out = [f"{h} {c.text}", ""]
    meta = [f"**Type:** {c.claim_type.replace('_', ' ')}"]
    if c.originator:
        meta.append(f"**Raised by:** {c.originator}")
    if c.origin_ref:
        meta.append(f"**Where:** {c.origin_ref}")
    out += ["  \n".join(meta), ""]
    if v:
        grade, confidence = shown_grade(v)
        conf = f", confidence {confidence:.2f}" if confidence is not None else ""
        who = "hand-graded gold set" if v.judged_by.startswith("gold") else v.judged_by
        review = " Needs review." if v.needs_review else ""
        out += [f"**Verdict:** {GRADE_NAMES.get(grade, grade)}{conf} (version {v.version}, {who}).{review}", ""]
        good = latest_graded(session, claim_id) if v.status == "needs_review" else None
        if good:
            conf = f", confidence {good.confidence:.2f}" if good.confidence is not None else ""
            out += [f"**Last verdict that counts:** {GRADE_NAMES.get(good.grade, good.grade)}{conf} (version {good.version}).", ""]
        if v.jury:
            out += [f"{h}# How the jury voted", ""] + [f"- {r['juror']}: {GRADE_NAMES.get(r.get('grade'), 'no usable verdict')}" for r in v.jury] + [""]
        if v.rationale:
            out += [f"{h}# Why", ""]
            for r in v.rationale:
                cites = "".join(f" [{num(ev_src[x])}]" for x in r.get("cites", []) if x in ev_src and ev_src[x])
                s = r["sentence"].rstrip()
                end = s[-1] if s and s[-1] in ".!?" else ""
                out.append(f"{s[:-1] if end else s}{cites}{end}")
            out.append("")
        if v.notes:
            out += [f"- {n}" for n in v.notes] + [""]
    for stance, title in STANCE_TITLES:
        items = [(ev, src) for ev, src in rows if ev.stance == stance]
        if items:
            out += [f"{h}# {title}", ""] + [f"- Tier {ev.tier}. {ev.summary} [{num(src)}]" for ev, src in items] + [""]
    for r in rivals(session, claim_id):
        label = "orthodox" if r["stance"] == "orthodox" else "alternative"
        conf = f", confidence {r['confidence']:.2f}" if r["confidence"] is not None else ""
        out += [f"{h}# The rival account", "", f"The {label} account: {r['text']} **{GRADE_NAMES.get(r['grade'], r['grade'])}**{conf}.", ""]
    if v and v.would_change_if:
        out += [f"{h}# What would change this verdict", "", v.would_change_if, ""]
    if v and v.open_questions:
        out += [f"{h}# Open questions", ""] + [f"- {q}" for q in v.open_questions] + [""]
    deps = session.query(Edge).filter_by(src=claim_id, rel="DEPENDS_ON").all()
    if deps:
        out += [f"{h}# Depends on", ""]
        for e in deps:
            d = session.get(Claim, e.dst)
            dv = latest_graded(session, e.dst)  # the one that caps this claim
            out.append(f"- {d.text if d else e.dst} ({GRADE_NAMES.get(dv.grade if dv else None)})")
        out.append("")
    if ref_rows:
        out += [f"{h}# References", ""] + [f"{i}. {_ref(s)}" for i, s in enumerate(ref_rows, 1)] + [""]
    return "\n".join(out)


def archive_dossier(session) -> str:
    claims = session.query(Claim).order_by(Claim.cluster, Claim.claim_id).all()
    head = [f"Truth-Decoder archive, exported {date.today().isoformat()}. {len(claims)} claims.",
            "Verdicts are only as good as the evidence on file; check items marked *Detail to verify*.", ""]
    return "\n".join(head) + "\n\n" + "\n\n---\n\n".join(claim_dossier(session, c.claim_id) for c in claims)
