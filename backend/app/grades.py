"""The verdict scale and how grades propagate along DEPENDS_ON edges."""

GRADES = [
    "documented",
    "established",
    "plausible_contested",
    "speculative",
    "unsupported",
    "contradicted",
    "fabricated_provenance",
    "untestable",
]

GRADE_NAMES = {"documented": "Documented", "established": "Established", "plausible_contested": "Contested",
               "speculative": "Speculative", "unsupported": "Unsupported", "contradicted": "Contradicted",
               "fabricated_provenance": "Fabricated source", "untestable": "Untestable", None: "Not graded"}

# Higher = better supported. "documented" (history) and "established" (empirical) share the top.
SUPPORT_RANK = {
    "fabricated_provenance": 0,
    "contradicted": 1,
    "unsupported": 2,
    "speculative": 3,
    "plausible_contested": 4,
    "established": 5,
    "documented": 5,
}

WEAK = {"unsupported", "contradicted", "fabricated_provenance"}
CLAIM_TYPES = ["historical_event", "textual_provenance", "empirical_world", "experiential", "metaphysical"]


def dependency_cap(dep_grade: str) -> str | None:
    """The strongest grade a claim may hold when it depends on a claim with dep_grade."""
    if dep_grade == "untestable" or dep_grade not in SUPPORT_RANK:
        return None
    if dep_grade in WEAK:
        return "unsupported"  # losing your premise removes support; it doesn't refute you
    return dep_grade


def propagate(own: str, dep_grades: list[str]) -> str:
    """Cap a claim's grade by its weakest dependency. Never raises a grade."""
    if own == "untestable" or own not in SUPPORT_RANK:
        return own
    result = own
    for dep in dep_grades:
        cap = dependency_cap(dep)
        if cap is not None and SUPPORT_RANK[cap] < SUPPORT_RANK[result]:
            result = cap
    return result


# Evidence is ranked by WHAT it is, never by who produced it or where it appeared.
# A measurement by an independent researcher counts the same as one by an academic;
# an argument in a journal is still an argument.
EVIDENCE_TYPES = {
    "replicated": "Replicated data: independent teams measured the same thing with the same method",
    "measurement": "Direct measurement: a scan, dating, excavation, experiment or field observation",
    "analysis": "Analysis of existing data: a review, meta-analysis, statistical or archival study",
    "primary_text": "Primary text or document: shows what was written or recorded, not whether it is true",
    "argument": "Argument or interpretation without new data, from any side",
    "testimony": "Testimony, anecdote, or a claim whose data hasn't been released",
}
TYPE_TIER = {t: i for i, t in enumerate(EVIDENCE_TYPES, start=1)}


def type_for_tier(tier: int) -> str:
    return list(EVIDENCE_TYPES)[min(max(int(tier), 1), 6) - 1]


# Kinds of source (where something appeared). Used for display and to suggest a starting
# evidence type; they never cap the tier.
KINDS = {"replication": "replicated", "consensus_review": "analysis", "peer_review": "measurement", "review": "analysis",
         "comment": "argument", "gov_report": "analysis", "conference": "measurement", "retraction": "primary_text",
         "preprint": "measurement", "dataset": "measurement", "book_specialist": "analysis", "lab_report": "measurement",
         "primary_text": "primary_text", "fact_check": "analysis", "book_advocate": "argument", "book": "argument",
         "press": "testimony", "self_published": "argument", "patent": "argument", "testimony": "testimony",
         "podcast": "testimony", "user_input": "testimony"}
LAYERS = ("advocate", "counter", "primary", "neutral")
STANCES = ("supports", "refutes", "qualifies", "context")
