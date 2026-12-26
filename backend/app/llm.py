"""Shared model plumbing and FakeLLM. Real provider clients live in app/providers.py."""
import json
import re

PAYLOAD_MARKER = "PAYLOAD_JSON:"


class LLMUnavailable(RuntimeError):
    """The model server can't be reached or refused the request."""


class LLMResponseError(ValueError):
    """The model answered, but not with parseable JSON."""


class LLMStopped(LLMResponseError):
    """The model ran out of room or declined. Asking again in the same way would only cost the same again."""


def parse_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    in_list = cleaned[: max(start, 0)].rstrip().endswith("[")  # one item of a list isn't the answer
    for part in (cleaned, "" if start == -1 or in_list else cleaned[start : end + 1]):
        try:
            out = json.loads(part)
        except json.JSONDecodeError:
            continue
        if isinstance(out, dict):
            return out
    raise LLMResponseError(f"Model output was not valid JSON: {text[:200]!r}")


def make_user(payload: dict, extra: str = "") -> str:
    body = f"{PAYLOAD_MARKER}\n{json.dumps(payload, ensure_ascii=False, indent=1)}"
    return f"{body}\n\n{extra}" if extra else body


def read_payload(user: str) -> dict:
    start = user.find(PAYLOAD_MARKER)
    if start == -1:
        return {}
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(user[start + len(PAYLOAD_MARKER) :].lstrip())
    return obj




class FakeLLM:
    """Deterministic stand-in used by tests and offline mode. Its 'judgments' are a tier
    heuristic, not reasoning; the UI labels verdicts from this mode as heuristic."""

    def name_for(self, role: str) -> str:
        return f"fake:{role}"

    def jurors(self) -> list[str]:
        return []

    def json(self, role: str, system: str, user: str) -> dict:
        payload = read_payload(user)
        return getattr(self, f"_{role}")(payload)

    def _extract(self, p):
        parts = re.split(r"(?<=[.!?])\s+", p.get("text", "").strip())
        claims = [{"text": s.strip(), "claim_type": "empirical_world", "originator": None, "entities": []} for s in parts if len(s.strip()) >= 20]
        return {"claims": claims}

    @staticmethod
    def _side(evidence, stances):
        return sorted((e for e in evidence if e.get("stance") in stances), key=lambda e: e["tier"])

    def _argue(self, p, stance, nothing):
        evidence = p.get("evidence", [])
        side = self._side(evidence, {stance, "qualifies"})[:3]
        return {"argument": [{"sentence": e["summary"], "cites": [e["id"]]} for e in side]
                or [{"sentence": nothing, "cites": [e["id"]]} for e in evidence[:1]]}

    def _advocate(self, p):
        return self._argue(p, "supports", "Nothing on file supports this claim directly.")

    def _critic(self, p):
        return self._argue(p, "refutes", "Nothing on file speaks against this claim directly.")

    def _scout(self, p):
        words = p.get("claim", {}).get("text", "").split()
        return {"queries": [{"query": " ".join(words[:8]), "aim": "support"},
                            {"query": " ".join(words[:6]) + " critique", "aim": "challenge"},
                            {"query": " ".join(words[:5]) + " independent research", "aim": "independent"}]}

    def _assess(self, p):
        src = p.get("source", {})
        return {"relevant": True, "stance": "context", "evidence_type": "analysis", "reason": "heuristic",
                "summary": f"{(src.get('title') or 'This source')[:90]} discusses the subject of the claim."}

    def _judge(self, p):
        evidence = p.get("evidence", [])
        claim_type = p.get("claim", {}).get("claim_type")
        sup = self._side(evidence, {"supports"})
        ref = self._side(evidence, {"refutes"})
        s = sup[0]["tier"] if sup else None
        r = ref[0]["tier"] if ref else None
        history = claim_type == "historical_event"
        if history and s and (r is None or s < r):
            grade = "documented"
        elif s and r and (max(s, r) <= 3 or history and s == r == 4):  # history rests on primary texts (tier 4)
            grade = "plausible_contested"
        elif r and (s is None or r < s):
            grade = "contradicted" if r <= 2 else "unsupported"
        elif s and (r is None or s < r):
            grade = "established" if s <= 2 else "speculative"
        else:
            grade = "speculative"
        rationale = [{"sentence": e["summary"], "cites": [e["id"]]} for e in (sup[:1] + ref[:1])]
        if not rationale and evidence:
            rationale = [{"sentence": evidence[0]["summary"], "cites": [evidence[0]["id"]]}]
        return {"grade": grade, "rationale": rationale, "would_change_if": "Stronger evidence on either side.",
                "open_questions": [], "confidence_adjustment": 0, "adjustment_reason": "heuristic",
                # A tier rule can't tell how a text filed for another claim bears on this one.
                "stances": {e["id"]: "irrelevant" for e in evidence if e.get("stance") == "unassessed"}}
