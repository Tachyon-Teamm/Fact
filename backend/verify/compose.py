"""The answer and the trace (ENGINE §8). Templates and data only: no LLM text anywhere (D-020).

- Citations: verified quotes that carried weight in the scorer, best first, at most 3 per side, numbered 1..n,
  each with a deep link to the quoted sentence (D-024).
- Context sources (fact-checkers): numbered after the citations, never scored. They can add the reason
  FACTCHECKERS_AGREE / FACTCHECKERS_DISAGREE but never change the label.
- Trace: every query, how much each retriever returned, every kept passage with its stance, every rejected item
  with its reason, and the scorer's numbers (D-023).
"""

from __future__ import annotations

from datetime import datetime

from backend.common.models import Citation, Claim, Passage, StanceLabel, Trace, Verdict
from backend.verify.next_steps import for_claim
from backend.verify.scorer import score, weight
from backend.verify.textcheck import deep_link

MAX_PER_SIDE = 3


def _cite(n: int, s: StanceLabel, p: Passage) -> Citation:
    return Citation(n=n, url=p.url, deep_link=deep_link(p.url, s.quote, p.page), domain=p.domain,
                    publisher=p.publisher, title=p.title, quote=s.quote, published_at=p.published_at,
                    stance=s.stance, tier=p.tier, snapshot_key=p.snapshot_key)


def _factchecker_reason(label: str, context: list[Citation]) -> list[str]:
    if label not in ("TRUE", "FALSE") or not context:
        return []
    want = "SUPPORTS" if label == "TRUE" else "REFUTES"
    other = "REFUTES" if label == "TRUE" else "SUPPORTS"
    stances = {c.stance for c in context}
    if other in stances:
        return ["FACTCHECKERS_DISAGREE"]
    if want in stances:
        return ["FACTCHECKERS_AGREE"]
    return []


def compose_verdict(claim: Claim, labelled: list[tuple[StanceLabel, Passage]], context: list[Citation], *,
                    queries: list[str], searched: dict[str, int], rejected: list[dict], now: datetime
                    ) -> Verdict:
    label, confidence, reasons, scores = score(labelled, claim.claim_type, now)

    weighted = [(weight(s, p, claim.claim_type, now), s, p) for s, p in labelled]
    counted = sorted((x for x in weighted if x[0] > 0), key=lambda x: -x[0])
    picked = ([x for x in counted if x[1].stance == "REFUTES"][:MAX_PER_SIDE] +
              [x for x in counted if x[1].stance == "SUPPORTS"][:MAX_PER_SIDE])
    picked.sort(key=lambda x: -x[0])
    citations = [_cite(i, s, p) for i, (_, s, p) in enumerate(picked, 1)]
    ctx = [c.model_copy(update={"n": len(citations) + i}) for i, c in enumerate(context, 1)]

    reasons = reasons + _factchecker_reason(label, ctx)

    n_of = {c.url + "|" + c.quote: c.n for c in citations}
    kept = [{"n": n_of.get(p.url + "|" + s.quote), "url": p.url, "tier": p.tier, "rerank": p.score,
             "stance": s.stance, "quote_verified": s.quote_verified,
             **({"grounding": s.grounding} if s.grounding is not None else {})}
            for s, p in labelled]
    trace_rejected = list(rejected)
    for s, p in labelled:
        if s.quote and not s.quote_verified:
            trace_rejected.append({"url": p.url, "reason": "quote_not_found"})
        elif s.grounding is not None and s.stance == "NOT_ENOUGH_INFO" and s.quote_verified:
            trace_rejected.append({"url": p.url, "reason": "not_grounded"})

    official_url = citations[0].url if citations else None
    return Verdict(
        claim=claim, label=label, confidence=confidence, citations=citations, context_sources=ctx,
        reason_codes=reasons, next_step=for_claim(label, claim.claim_type, official_url, queries),
        trace=Trace(queries=queries, searched=searched, kept=kept, rejected=trace_rejected, scores=scores),
    )


def error_verdict(claim: Claim, reason: str = "ERROR", queries: list[str] | None = None,
                  searched: dict[str, int] | None = None) -> Verdict:
    """CANNOT_VERIFY for a claim whose check failed or could not run. Never raises."""
    return Verdict(claim=claim, label="CANNOT_VERIFY", confidence=0.0, reason_codes=[reason],
                   next_step=for_claim("CANNOT_VERIFY", claim.claim_type, None, queries or []),
                   trace=Trace(queries=queries or [], searched=searched or {}))
