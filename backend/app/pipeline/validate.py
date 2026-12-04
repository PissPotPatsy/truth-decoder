"""Guards that keep model output tied to retrieved evidence."""
import re
from difflib import SequenceMatcher

from app.grades import GRADES

QUOTE_RE = re.compile(r'["\u201c]([^"\u201d]{12,})["\u201d]')
STANCES = {"supports", "refutes", "qualifies", "irrelevant"}
CAN_BE_UNTESTABLE = {"metaphysical", "experiential"}


def validate_argument(items, allowed: set[str]) -> list[str]:
    if not isinstance(items, list):
        return ["argument must be a list of {sentence, cites} objects"]
    errors = []
    for n, item in enumerate(items, 1):
        if not isinstance(item, dict):
            errors.append(f"item {n}: must be an object")
            continue
        sentence = str(item.get("sentence", "")).strip()
        cites = item.get("cites") or []
        if not sentence:
            errors.append(f"item {n}: empty sentence")
        if not isinstance(cites, list) or not cites:
            errors.append(f"item {n}: no citation for '{sentence[:60]}'")
            continue
        unknown = [str(c) for c in cites if c not in allowed]
        if unknown:
            errors.append(f"item {n}: unknown evidence id(s) {', '.join(unknown)}")
    return errors


def validate_judge(out: dict, allowed: set[str], claim_type: str) -> list[str]:
    errors = []
    grade = out.get("grade")
    if grade not in GRADES:
        errors.append(f"grade '{grade}' is not on the scale")
    if claim_type == "metaphysical" and grade != "untestable":
        errors.append("metaphysical claims must be graded untestable")
    if grade == "untestable" and claim_type not in CAN_BE_UNTESTABLE:
        errors.append(f"a {claim_type} claim can be tested; grade it on the evidence")
    rationale = out.get("rationale")
    if not rationale:
        errors.append("rationale is empty")
    else:
        errors += validate_argument(rationale, allowed)
    try:
        float(out.get("confidence_adjustment", 0) or 0)
    except (TypeError, ValueError):
        errors.append("confidence_adjustment must be a number")
    stances = out.get("stances") or {}
    if not isinstance(stances, dict):
        errors.append("stances must be an object")
    else:
        for k, v in stances.items():
            if k not in allowed:
                errors.append(f"stance given for unknown id {k}")
            elif v not in STANCES:
                errors.append(f"stance for {k} must be one of {sorted(STANCES)}")
    return errors


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip(" .,;:")


def _quote_found(quote: str, corpus: list[str], threshold: float) -> bool:
    q = _norm(quote)
    for text in corpus:
        t = _norm(text)
        if q in t:
            return True
        m = SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
        if m.size >= threshold * len(q):
            return True
    return False


def check_quotes(items, corpus: list[str], threshold: float = 0.9) -> list[str]:
    errors = []
    for item in items or []:
        sentence = str(item.get("sentence", "")) if isinstance(item, dict) else ""
        for quote in QUOTE_RE.findall(sentence):
            if not _quote_found(quote, corpus, threshold):
                errors.append(f"quoted text not found in the evidence: '{quote[:60]}'")
    return errors
