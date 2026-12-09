"""Claims and search queries (ENGINE §3, §4.1; D-028).

- Long inputs are cut to the 20 most check-worthy sentences by rules (no LLM), ARCHITECTURE §7.4.
- One LLM call returns ≤ max_claims claims, each with an exact input span and 2 official-style search queries
  (folding query writing into this call saves one LLM round trip per claim).
- Code drops every claim whose span is not really in the input.
- A short single question ("Is it true that …?") becomes one claim directly, with no LLM call.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import cast

from backend.common.config import load
from backend.common.models import Claim, ClaimType, InputText
from backend.verify.llm import CostMeter, MessagesClient, call_json, prompt
from backend.verify.textcheck import verify_span

CLAIM_TYPES = ["statistic", "scientific", "health", "scheme", "financial", "historical", "event", "quote", "other"]
CLAIMS_SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string"},
                    "span": {"type": "string"},
                    "claim_type": {"type": "string", "enum": CLAIM_TYPES},
                    "entities": {"type": "array", "items": {"type": "string"}},
                    "checkable": {"type": "boolean"},
                    "queries": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["claim", "span", "claim_type", "entities", "checkable", "queries"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["claims"],
    "additionalProperties": False,
}

# ---------- checkworthiness (ARCHITECTURE §7.4, C's own copy) ----------
_SENT = re.compile(r"(?<=[.!?।])\s+|\n+")
_NUMBER = re.compile(r"\d|₹|\brs\.?\b|%|\bpercent\b|\blakh\b|\bcrore\b", re.IGNORECASE)
_CUES = ("increased", "decreased", "doubled", "causes", "cures", "cure", "rate", "percent", "scheme", "free",
         "kills", "prevents", "banned", "announced", "launched", "giving", "deadline", "price")
_COMPARE = ("more than", "less than", "highest", "lowest", "never", "always", "100%", "only", "first", "every")
_ATTRIB = ("according to", "studies show", "government announced", "who says", "ministry", "said", "says")
_HEDGE = ("i think", "i believe", "in my view", "i feel", "imo")
_PROCEDURAL = ("thank you", "good morning", "good night", "forwarded", "please share", "share this")
_ENTITY = re.compile(r"\b[A-Z][a-zA-Z]{2,}|\b[A-Z]{2,}\b")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s and s.strip()]


def checkworthiness(sentence: str) -> int:
    s = sentence.lower()
    score = 0
    if _NUMBER.search(sentence):
        score += 2
    score += min(3, len(set(_ENTITY.findall(sentence[1:]))))  # skip the sentence-initial capital
    if any(c in s for c in _CUES):
        score += 2
    if any(c in s for c in _COMPARE):
        score += 1
    if any(c in s for c in _ATTRIB):
        score += 1
    if s.rstrip().endswith("?"):
        score -= 3
    if any(h in s for h in _HEDGE):
        score -= 2
    if len(s.split()) < 6:
        score -= 3
    if any(p in s for p in _PROCEDURAL):
        score -= 3
    return score


def top_sentences(text: str, n: int = 20) -> list[str]:
    """The n most check-worthy sentences, kept in their original order."""
    sents = sentences(text)
    if len(sents) <= n:
        return sents
    ranked = sorted(range(len(sents)), key=lambda i: (-checkworthiness(sents[i]), i))[:n]
    return [sents[i] for i in sorted(ranked)]


# ---------- the short-question path ----------
_QUESTION_PREFIX = re.compile(
    r"^\s*(?:is it (?:true|correct|real) that|is it true|did you know that|fact check:?|verify:?|check:?)\s*",
    re.IGNORECASE)
_TYPE_HINTS: list[tuple[ClaimType, tuple[str, ...]]] = [
    ("health", ("cure", "cures", "vaccine", "covid", "cancer", "disease", "medicine", "drug", "virus", "doctor",
                "health", "diabetes", "infection", "tablet")),
    ("scheme", ("scheme", "yojana", "government is giving", "free ", "subsidy", "registration", "pm ")),
    ("financial", ("rbi", "sebi", "bank", "interest rate", "gst", "tax", "rupee", "inflation")),
    ("statistic", ("%", "percent", "per cent", "lakh", "crore", "million", "rate")),
]


def guess_type(text: str) -> ClaimType:
    s = f" {text.lower()} "
    for t, words in _TYPE_HINTS:
        if any(w in s for w in words):
            return t
    return "other"


def is_short_question(text: str) -> bool:
    t = text.strip()
    return len(t) <= 300 and len(sentences(t)) == 1 and (t.endswith("?") or bool(_QUESTION_PREFIX.match(t)))


def question_claim(text: str) -> Claim:
    t = text.strip()
    body = _QUESTION_PREFIX.sub("", t).rstrip("?").strip() or t
    return Claim(claim_id="c1", text=body[:1].upper() + body[1:], span=t, claim_type=guess_type(body))


# ---------- LLM extraction ----------
@dataclass
class FoundClaim:
    claim: Claim
    llm_queries: list[str] = field(default_factory=list)


def _locate(span: str, inp: InputText) -> tuple[float | None, int | None]:
    for seg in inp.segments:
        if verify_span(span, seg.text):
            return seg.start_s, seg.page
    return None, None


def find_claims(inp: InputText, *, client: MessagesClient | None = None,
                meter: CostMeter | None = None) -> list[FoundClaim]:
    """Claims with verified spans, plus the LLM's official-style search queries for each."""
    cfg = load("engine")
    full = "\n".join(s.text for s in inp.segments).strip()
    if not full:
        return []
    if is_short_question(full):
        return [FoundClaim(question_claim(full))]

    sents = top_sentences(full, 20)
    body = "\n".join(sents) if len(sentences(full)) > 20 else full
    system = prompt("claim_extract").replace("{max_claims}", str(cfg["max_claims"]))
    title = f"Title: {inp.title}\n" if inp.title else ""
    data = call_json(system, f"{title}<input>\n{body}\n</input>", CLAIMS_SCHEMA, client=client, meter=meter)

    out: list[FoundClaim] = []
    seen: set[str] = set()
    for item in data.get("claims", []):
        if not item.get("checkable", True):
            continue
        span = (item.get("span") or "").strip()
        text = (item.get("claim") or "").strip()
        if not span or not text or not verify_span(span, full):
            continue  # D-028: never check a claim the person did not make
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        start_s, page = _locate(span, inp)
        raw_type = item.get("claim_type")
        ctype = cast(ClaimType, raw_type if raw_type in CLAIM_TYPES else "other")
        claim = Claim(claim_id=f"c{len(out) + 1}", text=text, span=span, claim_type=ctype,
                      entities=[e for e in item.get("entities", []) if isinstance(e, str)][:6],
                      start_s=start_s, page=page)
        out.append(FoundClaim(claim, [q for q in item.get("queries", []) if isinstance(q, str)]))
        if len(out) >= cfg["max_claims"]:
            break
    return out


def extract_claims(inp: InputText, *, client: MessagesClient | None = None,
                   meter: CostMeter | None = None) -> list[Claim]:
    return [f.claim for f in find_claims(inp, client=client, meter=meter)]


# ---------- queries ----------
_STOP = frozenset(
    ["a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "of", "to", "in", "on", "for", "and", "or", "but", "with", "by", "at", "from", "that", "this", "these", "those", "it", "its", "as", "into", "than", "then", "so", "such", "will", "would", "can", "could", "should", "may", "might", "has", "have", "had", "do", "does", "did", "not", "no", "all", "every", "any", "some", "our", "your", "their", "his", "her", "they", "them", "we", "you", "i", "he", "she", "who", "whom", "which", "what", "when", "where", "why", "how", "forwarded", "share", "please", "today", "now", "just", "also", "very"])
_NUM = re.compile(r"(?:₹|rs\.?\s?)?\d[\d,.]*\s?%?(?:\s?(?:lakh|crore|million|billion))?", re.IGNORECASE)


def keywords(text: str, limit: int = 10) -> str:
    words = [w for w in re.findall(r"[\w₹%]+", text.lower()) if w not in _STOP]
    return " ".join(words[:limit])


def make_queries(claim: Claim, llm_queries: list[str] | None = None) -> list[str]:
    """Templates first, then the LLM's official-style phrasings; deduplicated, at most max_queries_per_claim."""
    cap = load("engine")["max_queries_per_claim"]
    numbers = " ".join(m.group(0).strip() for m in _NUM.finditer(claim.text))[:60]
    ents = " ".join(claim.entities[:3])
    candidates = [
        keywords(claim.text),
        *(llm_queries or [])[:2],
        f"{ents} {numbers}".strip(),
    ]
    if claim.claim_type in ("scheme", "health", "financial") and claim.entities:
        candidates.append(f"{claim.entities[0]} official")
    out: list[str] = []
    seen: set[str] = set()
    for q in candidates:
        q = " ".join(q.split())[:200]
        k = q.lower()
        if len(q.split()) >= 2 and k not in seen:
            seen.add(k)
            out.append(q)
    return out[:cap]
