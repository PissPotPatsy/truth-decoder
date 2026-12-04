"""Shared model plumbing and FakeLLM. Real provider clients live in app/providers.py."""
import json
import re

PAYLOAD_MARKER = "PAYLOAD_JSON:"


class LLMUnavailable(RuntimeError):
    """The model server can't be reached or refused the request."""


class LLMResponseError(ValueError):
    """The model answered, but not with parseable JSON."""


def parse_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                pass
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

    def _advocate(self, p):
        side = self._side(p.get("evidence", []), {"supports", "qualifies"})[:3]
        return {"argument": [{"sentence": e["summary"], "cites": [e["id"]]} for e in side]}

    def _critic(self, p):
        side = self._side(p.get("evidence", []), {"refutes", "qualifies"})[:3]
        return {"argument": [{"sentence": e["summary"], "cites": [e["id"]]} for e in side]}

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
        if claim_type == "historical_event" and s and (r is None or s <= r):
            grade = "documented"
        elif r and (s is None or r < s):
            grade = "contradicted" if r <= 2 else "unsupported"
        elif s and r and s == r:
            grade = "plausible_contested" if s <= 3 else "unsupported"
        elif s and r is None:
            grade = "established" if s <= 2 else "speculative"
        elif s and r:
            grade = "established" if s <= 2 and r >= 4 else "plausible_contested"
        else:
            grade = "speculative"
        rationale = [{"sentence": e["summary"], "cites": [e["id"]]} for e in (sup[:1] + ref[:1])]
        if not rationale and evidence:
            rationale = [{"sentence": evidence[0]["summary"], "cites": [evidence[0]["id"]]}]
        return {"grade": grade, "rationale": rationale, "would_change_if": "Stronger evidence on either side.",
                "open_questions": [], "confidence_adjustment": 0, "adjustment_reason": "heuristic", "stances": {}}
