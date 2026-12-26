"""Guards that keep model output tied to retrieved evidence."""
import math
import re
from difflib import SequenceMatcher

from app.grades import GRADES

# Quotes are read in pairs from left to right. An apostrophe inside a word is never a quote mark.
QUOTE_RES = (re.compile(r"""(?<!\d)["\u201c](?=\S)([^"\u201c\u201d]+)(?<=\S)["\u201d]"""),
             re.compile(r"""(?<!\w)['\u2018](?=\S)((?:[^'\u2018\u2019"\u201c\u201d]|(?<=\w)['\u2019](?=\w))+)(?<=\S)['\u2019](?!\w)"""))
MIN_QUOTE = 12
# What a near-verbatim quote may not change: figures, eras and "not".
FIXED_RE = re.compile(r"\d+(?:[.,]\d+)*|\b(?:bce?|ce|ad|bp|not|no|never|without)\b|n't\b")
STANCES = {"supports", "refutes", "qualifies", "irrelevant"}
TABLE_STANCES = {"context", "unassessed"}  # labels from the evidence table; a judge that echoes them says nothing new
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
        unknown = [str(c)[:60] for c in cites if not isinstance(c, str) or c not in allowed]
        if unknown:
            errors.append(f"item {n}: unknown evidence id(s) {', '.join(unknown)}")
    return errors


def validate_judge(out: dict, allowed: set[str], claim_type: str) -> list[str]:
    errors = []
    grade = out.get("grade")
    if grade not in GRADES:
        errors.append(f"grade {str(grade)[:60]!r} is not on the scale")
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
        if not math.isfinite(float(out.get("confidence_adjustment", 0) or 0)):
            raise ValueError
    except (TypeError, ValueError):
        errors.append("confidence_adjustment must be a number")
    stances = out.get("stances") or {}
    if not isinstance(stances, dict):
        errors.append("stances must be an object")
    else:
        for k, v in stances.items():
            if k not in allowed:
                errors.append(f"stance given for unknown id {k[:60]}")
            elif not isinstance(v, str) or v not in STANCES | TABLE_STANCES:
                errors.append(f"stance for {k} must be one of {sorted(STANCES)}")
    return errors


def _norm(text: str) -> str:
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-"})
    return re.sub(r"\s+", " ", text.lower()).strip(" .,;:")


def _quote_found(quote: str, corpus: list[str], threshold: float) -> bool:
    q = _norm(quote)
    for text in corpus:
        t = _norm(text)
        if q in t:
            return True
        m = SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
        there = t[max(0, m.a - m.b - 5): m.a - m.b + len(q) + 5]
        if m.size >= threshold * len(q) and set(FIXED_RE.findall(q)) <= set(FIXED_RE.findall(there)):
            return True
    return False


def check_quotes(items, corpus, threshold: float = 0.9, shared: tuple = ()) -> list[str]:
    """Quoted text must appear in the evidence. With `corpus` as {id: text}, it must appear in an item the sentence cites.
    `shared` holds texts any sentence may quote, such as the claim itself."""
    errors = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        sentence, cites = str(item.get("sentence", "")), item.get("cites")
        texts = corpus
        if isinstance(corpus, dict):
            texts = [corpus[c] for c in cites if isinstance(c, str) and c in corpus] if isinstance(cites, list) else []
        for quote in (q for r in QUOTE_RES for q in r.findall(sentence)):
            if len(quote) >= MIN_QUOTE and not _quote_found(quote, [*texts, *shared], threshold):
                errors.append(f"quoted text not found in the evidence cited: '{quote[:60]}'")
    return errors
