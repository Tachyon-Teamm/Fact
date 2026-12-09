"""Stance labelling (LLM) + quote verification (code) + optional grounding cross-check (ENGINE §6).

The LLM labels; code decides whether the label counts. A quote that is not in the passage turns the label into
NOT_ENOUGH_INFO with quote_verified=False (it then weighs nothing in the scorer). A verified quote is replaced
by the source's own wording, so the user always sees the passage's exact text.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from backend.common.config import load
from backend.common.models import Claim, Passage, StanceLabel
from backend.verify.llm import CostMeter, MessagesClient, call_json, prompt
from backend.verify.textcheck import verify_quote

STANCE_SCHEMA = {
    "type": "object",
    "properties": {
        "labels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "stance": {"type": "string", "enum": ["SUPPORTS", "REFUTES", "NOT_ENOUGH_INFO"]},
                    "confidence": {"type": "string", "enum": ["high", "med", "low"]},
                    "quote": {"type": "string"},
                },
                "required": ["n", "stance", "confidence", "quote"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["labels"],
    "additionalProperties": False,
}

GroundingFn = Callable[[str, str], float]  # (claim, passage_text) → grounding score 0..1


def _date(p: Passage) -> str:
    return p.published_at.date().isoformat() if p.published_at else "undated"


def _render(claim: Claim, passages: list[Passage]) -> str:
    parts = [f"<claim>{claim.text}</claim>", ""]
    for i, p in enumerate(passages, 1):
        publisher = p.publisher.replace('"', "'")
        parts.append(f'<passage n="{i}" publisher="{publisher}" date="{_date(p)}">\n{p.text}\n</passage>')
    return "\n".join(parts)


def label_stance(claim: Claim, passages: list[Passage], *, client: MessagesClient | None = None,
                 meter: CostMeter | None = None, grounding: GroundingFn | None = None) -> list[StanceLabel]:
    """One StanceLabel per passage, in the same order. Raises LLMError if the LLM fails after its retry."""
    if not passages:
        return []
    data = call_json(prompt("stance"), _render(claim, passages), STANCE_SCHEMA, client=client, meter=meter)
    by_n = {int(x["n"]): x for x in data.get("labels", []) if isinstance(x.get("n"), int)}

    cfg = load("engine")
    if grounding is None and cfg.get("cross_check") and os.environ.get("FC_GUARDRAIL_ID"):
        grounding = bedrock_grounding

    out: list[StanceLabel] = []
    for i, p in enumerate(passages, 1):
        raw = by_n.get(i)
        if raw is None:
            out.append(StanceLabel(passage_id=p.passage_id, stance="NOT_ENOUGH_INFO", confidence="low", quote="",
                                   quote_verified=False))
            continue
        stance, conf, quote = raw["stance"], raw["confidence"], (raw.get("quote") or "").strip()
        if stance == "NOT_ENOUGH_INFO":
            out.append(StanceLabel(passage_id=p.passage_id, stance=stance, confidence=conf, quote=quote,
                                   quote_verified=False))
            continue
        ok, start, end = verify_quote(quote, p.text)
        if not ok:  # Review Focus 2: a paraphrased or invented quote never counts
            out.append(StanceLabel(passage_id=p.passage_id, stance="NOT_ENOUGH_INFO", confidence=conf,
                                   quote=quote, quote_verified=False))
            continue
        label = StanceLabel(passage_id=p.passage_id, stance=stance, confidence=conf, quote=p.text[start:end],
                            quote_verified=True)
        if grounding is not None and stance == "SUPPORTS":
            try:
                g = float(grounding(claim.text, p.text))
            except Exception:  # noqa: BLE001 — the cross-check is an extra guard, not a dependency
                g = None
            if g is not None:
                label.grounding = round(g, 3)
                if g < cfg["grounding_min"]:  # ENGINE §6.3: not grounded → doesn't count
                    label.stance = "NOT_ENOUGH_INFO"
        out.append(label)
    return out


def bedrock_grounding(claim: str, passage_text: str) -> float:
    """Bedrock Guardrails contextual grounding score (ENGINE §6.3). Needs FC_GUARDRAIL_ID (+ FC_GUARDRAIL_VERSION)."""
    import boto3  # lazy: never needed offline

    rt = boto3.client("bedrock-runtime", region_name=load("models").get("region", "us-east-1"))
    resp = rt.apply_guardrail(
        guardrailIdentifier=os.environ["FC_GUARDRAIL_ID"],
        guardrailVersion=os.environ.get("FC_GUARDRAIL_VERSION", "DRAFT"),
        source="OUTPUT",
        content=[
            {"text": {"text": passage_text, "qualifiers": ["grounding_source"]}},
            {"text": {"text": claim, "qualifiers": ["query"]}},
            {"text": {"text": claim, "qualifiers": ["guard_content"]}},
        ],
    )
    for a in resp.get("assessments", []):
        for f in a.get("contextualGroundingPolicy", {}).get("filters", []):
            if f.get("type") == "GROUNDING":
                return float(f["score"])
    return 1.0
