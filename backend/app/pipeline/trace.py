"""Level 2: provenance tracing, the kill-switch, and dependency lookup."""
from dataclasses import asdict, dataclass, field

from app.grades import WEAK
from app.models import Claim, Edge, EvidenceItem, Source, Verdict

KILLABLE = {"textual_provenance", "empirical_world"}


@dataclass
class TraceResult:
    claim_id: str
    primary_sources: list[dict] = field(default_factory=list)
    killed: bool = False
    kill_reason: str = ""
    kill_evidence: list[str] = field(default_factory=list)
    dependencies: list[dict] = field(default_factory=list)
    dep_weak: bool = False

    def to_dict(self):
        return asdict(self)


def latest_graded(session, claim_id):
    return (session.query(Verdict)
            .filter(Verdict.claim_id == claim_id, Verdict.grade.isnot(None))
            .order_by(Verdict.version.desc()).first())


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
            for ev_id in src.provenance_evidence or []:
                if session.get(EvidenceItem, ev_id) and ev_id not in result.kill_evidence:
                    result.kill_evidence.append(ev_id)

    for edge in session.query(Edge).filter_by(src=claim_id, rel="DEPENDS_ON"):
        v = latest_graded(session, edge.dst)
        result.dependencies.append({"claim_id": edge.dst, "grade": v.grade if v else None})
    result.dep_weak = any(d["grade"] in WEAK for d in result.dependencies)
    return result
