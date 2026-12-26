"""Level 2: provenance tracing, the kill-switch, and dependency lookup."""
from dataclasses import asdict, dataclass, field

from app.grades import TYPE_TIER, WEAK
from app.models import Claim, Edge, EvidenceItem, Source, Verdict

KILLABLE = {"textual_provenance", "empirical_world"}


@dataclass
class TraceResult:
    claim_id: str
    primary_sources: list[dict] = field(default_factory=list)
    killed: bool = False
    kill_reason: str = ""
    kill_evidence: list[str] = field(default_factory=list)
    provenance_findings: list[dict] = field(default_factory=list)  # false origins, also when the kill switch is lifted
    lifted_by: list[str] = field(default_factory=list)  # independent evidence that lets the claim be judged anyway
    dependencies: list[dict] = field(default_factory=list)
    dep_weak: bool = False

    def to_dict(self):
        return asdict(self)


def latest_graded(session, claim_id):
    """The latest verdict that counts. Status needs_review means the judge's answer was rejected, whatever grade it gave."""
    return (session.query(Verdict)
            .filter(Verdict.claim_id == claim_id, Verdict.grade.isnot(None), Verdict.status != "needs_review")
            .order_by(Verdict.version.desc()).first())


def _independent_support(session, claim_id, discredited: set[str]) -> list[str]:
    """Replicated (tier 1) evidence for the claim from sources that are sound and aren't the discredited one."""
    rows = (session.query(EvidenceItem, Source).join(Source, EvidenceItem.source_id == Source.source_id)
            .filter(EvidenceItem.claim_id == claim_id, EvidenceItem.stance == "supports", EvidenceItem.tier == TYPE_TIER["replicated"]))
    return [ev.evidence_id for ev, src in rows
            if src.source_id not in discredited and src.provenance_status != "fabricated" and not src.is_retracted]


def trace_claim(session, claim_id: str) -> TraceResult:
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise KeyError(claim_id)
    result = TraceResult(claim_id=claim_id)

    for edge in session.query(Edge).filter_by(src=claim_id, rel="DERIVED_FROM"):
        src = session.get(Source, edge.dst)
        if src is None:
            continue
        result.primary_sources.append({"source_id": src.source_id, "title": src.title, "year": src.year,
                                       "provenance_status": src.provenance_status, "note": src.provenance_note})
        if src.provenance_status == "fabricated" and claim.claim_type in KILLABLE:
            result.killed = True
            result.kill_reason = src.provenance_note or f"{src.title} has fabricated provenance."
            result.provenance_findings.append({"source_id": src.source_id, "source": src.title, "finding": result.kill_reason})
            for ev_id in src.provenance_evidence or []:
                if session.get(EvidenceItem, ev_id) and ev_id not in result.kill_evidence:
                    result.kill_evidence.append(ev_id)

    if result.killed:
        result.lifted_by = _independent_support(session, claim_id, {f["source_id"] for f in result.provenance_findings})
        result.killed = not result.lifted_by

    for edge in session.query(Edge).filter_by(src=claim_id, rel="DEPENDS_ON"):
        v = latest_graded(session, edge.dst)
        result.dependencies.append({"claim_id": edge.dst, "grade": v.grade if v else None})
    result.dep_weak = any(d["grade"] in WEAK for d in result.dependencies)
    return result
