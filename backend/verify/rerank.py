"""Rerank (ENGINE §5): Cohere Rerank 3.5 on Bedrock scores each (claim, passage) pair.

Order of operations, each drop logged with a reason for the trace:
    dedupe by passage_id (`duplicate`) → score → drop below min_rerank (`low_relevance`)
    → at most max_per_domain per domain (`domain_cap`) → keep the top rerank_keep (`below_top_k`)

If the reranker is unavailable we fall back to a lexical score and say so in the trace, rather than failing.
"""

from __future__ import annotations

import json
import os
import logging
from collections.abc import Callable
from functools import cache

from rapidfuzz import fuzz

from backend.common.config import load
from backend.common.models import Passage

log = logging.getLogger(__name__)

ScoreFn = Callable[[str, list[str]], list[float]]  # (claim, texts) → relevance 0..1, same order
MAX_DOC_CHARS = 4000


@cache
def _bedrock():
    import boto3  # lazy: offline tests never need AWS
    from botocore.config import Config

    return boto3.client("bedrock-runtime", region_name=load("models").get("region", "us-east-1"),
                        config=Config(read_timeout=10, retries={"max_attempts": 2}))


def cohere_scores(claim: str, texts: list[str]) -> list[float]:
    body = {"api_version": 2, "query": claim, "documents": [t[:MAX_DOC_CHARS] for t in texts],
            "top_n": len(texts)}
    resp = _bedrock().invoke_model(modelId=load("models").get("rerank", "cohere.rerank-v3-5:0"),
                                   body=json.dumps(body), accept="application/json",
                                   contentType="application/json")
    return parse_cohere(json.loads(resp["body"].read()), len(texts))


def parse_cohere(data: dict, n: int) -> list[float]:
    """Cohere rerank response → scores in input order. Tolerant of either key spelling; strict on shape."""
    results = data.get("results")
    if not isinstance(results, list):
        raise TypeError("rerank response has no results list")
    scores = [0.0] * n
    for r in results:
        i = int(r["index"])
        s = r.get("relevance_score", r.get("relevanceScore"))
        if s is None or not 0 <= i < n:
            raise ValueError("unexpected rerank result item")
        scores[i] = float(s)
    return scores


def lexical_scores(claim: str, texts: list[str]) -> list[float]:
    return [fuzz.token_set_ratio(claim.lower(), t.lower()) / 100 for t in texts]


def rerank(claim: str, passages: list[Passage], *, score_fn: ScoreFn | None = None
           ) -> tuple[list[Passage], list[dict]]:
    """(kept passages best first, with .score = rerank score; rejected {url, reason[, rerank]})."""
    cfg = load("engine")
    rejected: list[dict] = []

    unique: list[Passage] = []
    seen: set[str] = set()
    for p in passages:
        if p.passage_id in seen:
            rejected.append({"url": p.url, "reason": "duplicate"})
            continue
        seen.add(p.passage_id)
        unique.append(p)
    if not unique:
        return [], rejected

    texts = [p.text for p in unique]
    try:
        local = os.environ.get("FC_LOCAL") and score_fn is None
        scores = (local_scores if local else (score_fn or cohere_scores))(claim, texts)
        if len(scores) != len(texts):
            raise ValueError("reranker returned the wrong number of scores")
    except Exception as e:  # noqa: BLE001 — degrade, never fail the claim
        log.warning("reranker unavailable, using lexical scores: %s", type(e).__name__)
        rejected.append({"url": "(reranker)", "reason": f"rerank_unavailable:{type(e).__name__}; used lexical"})
        scores = lexical_scores(claim, texts)

    cap = int(os.environ.get("FC_MAX_PER_DOMAIN") or cfg["max_per_domain"])
    keep = int(os.environ.get("FC_RERANK_KEEP") or cfg["rerank_keep"])
    ranked = sorted(zip(unique, scores), key=lambda ps: -ps[1])
    kept: list[Passage] = []
    per_domain: dict[str, int] = {}
    for p, s in ranked:
        s = round(float(s), 4)
        if s < float(os.environ.get("FC_MIN_RERANK") or cfg["min_rerank"]):
            rejected.append({"url": p.url, "reason": "low_relevance", "rerank": s})
            continue
        if per_domain.get(p.domain, 0) >= cap:
            rejected.append({"url": p.url, "reason": "domain_cap", "rerank": s})
            continue
        if len(kept) >= keep:
            rejected.append({"url": p.url, "reason": "below_top_k", "rerank": s})
            continue
        per_domain[p.domain] = per_domain.get(p.domain, 0) + 1
        kept.append(p.model_copy(update={"score": s}))
    return kept, rejected


# ---------- local mode: semantic scores from an Ollama embedding model ----------
LOCAL_EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")


def _ollama_embed(texts: list[str]) -> list[list[float]]:
    import httpx

    from backend.verify.llm import OLLAMA_URL

    r = httpx.post(f"{OLLAMA_URL}/api/embed", json={"model": LOCAL_EMBED_MODEL, "input": texts}, timeout=120.0)
    r.raise_for_status()
    return r.json()["embeddings"]


def local_scores(claim: str, texts: list[str]) -> list[float]:
    """Cosine similarity (claim vs passage) from a local embedding model, blended with the lexical score so
    exact names and numbers still count. Falls back to lexical alone if Ollama has no embedding model."""
    lex = lexical_scores(claim, texts)
    try:
        vecs = _ollama_embed([f"search_query: {claim}"] + [f"search_document: {t[:MAX_DOC_CHARS]}" for t in texts])
    except Exception as e:  # noqa: BLE001
        log.warning("local embeddings unavailable, lexical only: %s", type(e).__name__)
        return lex
    import math

    q = vecs[0]
    qn = math.sqrt(sum(x * x for x in q)) or 1.0
    out = []
    for v, lx in zip(vecs[1:], lex):
        vn = math.sqrt(sum(x * x for x in v)) or 1.0
        cos = sum(a * b for a, b in zip(q, v)) / (qn * vn)
        out.append(round(0.7 * max(0.0, cos) + 0.3 * lx, 4))
    return out
