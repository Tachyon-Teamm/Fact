"""The real `run_check` (ENGINE §2): request → input → claims → search → rerank → stance → score → answer.

Every outside dependency lives in `Deps`, so tests swap any of them for a fake. B's functions are looked up
through their modules at call time, so B's real bodies are picked up with no change here.

Guarantees:
- one failing claim becomes CANNOT_VERIFY with reason ERROR; the others still finish
- a failing retriever gives fewer passages, never an exception
- each progress stage is reported once (A appends every report to Job.steps)
"""

from __future__ import annotations

import logging
import threading
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import UTC, datetime

from backend.common.config import load
from backend.common.models import (
    CheckRequest,
    CheckResult,
    Claim,
    InputText,
    Passage,
    Step,
    StepName,
    Verdict,
)
from backend.verify import factcheck, web
from backend.verify import rerank as rerank_mod
from backend.verify.claims import FoundClaim, find_claims, make_queries, sentences
from backend.verify.compose import compose_verdict, error_verdict
from backend.verify.llm import CostMeter, MessagesClient
from backend.verify.stance import label_stance
from backend.verify.tiers import tier_for

log = logging.getLogger(__name__)

CLAIM_WORKERS = 5

STEP_DETAIL: dict[str, str] = {
    "reading": "Reading your input",
    "finding_claims": "Finding the claims to check",
    "searching": "Searching official sources",
    "ranking": "Ranking the most relevant passages",
    "checking_quotes": "Checking every quote word for word",
    "scoring": "Deciding the verdict",
    "pricing": "Checking every line against official prices",
}


def _b_read_input(req):
    from backend.ingest import api
    return api.read_input(req)


def _b_search_corpus(query, k=30):
    from backend.search import api
    return api.search_corpus(query, k)


def _b_parse_bill(req):
    from backend.bills import api
    return api.parse_bill(req)


def _check_charges(meta, lines, viewer_country):
    from backend.price.rules import check_charges
    return check_charges(meta, lines, viewer_country)


@dataclass
class Deps:
    read_input: Callable = _b_read_input
    search_corpus: Callable = _b_search_corpus
    parse_bill: Callable = _b_parse_bill
    check_charges: Callable = _check_charges
    search_web: Callable = web.search_web
    fetch_pages: Callable = web.fetch_pages
    search_factchecks: Callable = factcheck.search_factchecks
    rerank_score: Callable | None = None  # None → Cohere on Bedrock
    llm: MessagesClient | None = None  # None → Claude Haiku on Bedrock
    grounding: Callable | None = None
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))


class StageReporter:
    """Reports each stage once, the first time any claim completes it (thread-safe)."""

    def __init__(self, report: Callable[[Step], None]):
        self._report, self._seen, self._lock = report, set(), threading.Lock()

    def __call__(self, name: StepName, detail: str | None = None) -> None:
        with self._lock:
            if name in self._seen:
                return
            self._seen.add(name)
        try:
            self._report(Step(name=name, detail=detail or STEP_DETAIL[name], done=True))
        except Exception as e:  # noqa: BLE001 — a progress-UI failure must never fail the check
            log.warning("progress report failed: %s", type(e).__name__)


def _gather(claim: Claim, queries: list[str], deps: Deps) -> tuple[list[Passage], list, dict, list[dict]]:
    """Corpus + web + fact-check context in parallel, within the retrieval deadline.

    Returns (candidates, context, searched, rejected). A retriever that errors or misses the deadline
    contributes nothing and leaves a `search_error` / `timeout` entry in the trace.
    """
    cfg = load("engine")
    deadline = float(os.environ.get("FC_RETRIEVAL_S") or cfg["deadlines_s"]["retrieval"])
    rejected: list[dict] = []

    def corpus() -> tuple[list[Passage], list[dict]]:
        best: dict[str, Passage] = {}
        errors: list[dict] = []  # own list: this may still be running after the deadline
        for q in queries:
            try:
                for p in deps.search_corpus(q, cfg["corpus_k"]):
                    if p.passage_id not in best or p.score > best[p.passage_id].score:
                        best[p.passage_id] = p
            except Exception as e:  # noqa: BLE001
                errors.append({"url": f"corpus:{q}", "reason": f"search_error:{type(e).__name__}"})
        return sorted(best.values(), key=lambda p: -p.score)[: cfg["corpus_k"]], errors

    def result(fut, name: str, empty):
        try:
            return fut.result(timeout=deadline)
        except FutureTimeout:
            log.warning("%s retrieval timed out for %s", name, claim.claim_id)
            rejected.append({"url": name, "reason": "timeout"})
        except Exception as e:  # noqa: BLE001
            log.warning("%s retrieval failed for %s: %s", name, claim.claim_id, type(e).__name__)
            rejected.append({"url": name, "reason": f"search_error:{type(e).__name__}"})
        return empty

    pool = ThreadPoolExecutor(max_workers=3)
    try:
        f_corpus = pool.submit(corpus)
        f_web = pool.submit(deps.search_web, queries)
        f_fc = pool.submit(deps.search_factchecks, claim.text)
        corpus_ps, corpus_err = result(f_corpus, "corpus", ([], []))
        web_ps, web_rej = result(f_web, "web", ([], []))
        context = result(f_fc, "factcheck", [])
    finally:
        pool.shutdown(wait=False, cancel_futures=True)  # never wait on a straggler past the deadline
    rejected += corpus_err + web_rej

    lead_ps: list[Passage] = []
    leads = factcheck.official_leads(context)
    if leads:
        try:
            lead_ps, lead_rej = deps.fetch_pages(leads, queries)
            rejected += lead_rej
        except Exception as e:  # noqa: BLE001
            rejected.append({"url": "leads", "reason": f"fetch_error:{type(e).__name__}"})

    candidates: list[Passage] = []
    for p in corpus_ps + web_ps + lead_ps:
        if p.passage_id.startswith("sample-") or p.text.startswith("[SAMPLE]"):
            rejected.append({"url": p.url, "reason": "sample_data"})  # a stub's placeholder is never evidence
            continue
        if tier_for(p.url) is None:  # defence in depth: nothing off the allowlist becomes evidence
            rejected.append({"url": p.url, "reason": "not_allowlisted"})
            continue
        candidates.append(p)
    searched = {"corpus": len(corpus_ps), "web": len(web_ps) + len(lead_ps), "factcheck": len(context)}
    return candidates, context, searched, rejected


def verify_claim(found: FoundClaim, deps: Deps, meter: CostMeter, stage: StageReporter) -> Verdict:
    claim = found.claim
    queries = make_queries(claim, found.llm_queries)
    searched: dict[str, int] = {}
    try:
        candidates, context, searched, rejected = _gather(claim, queries, deps)
        stage("searching", f"Searched {sum(searched.values())} sources")
        kept, rr_rejected = rerank_mod.rerank(claim.text, candidates, score_fn=deps.rerank_score)
        stage("ranking")
        stances = label_stance(claim, kept, client=deps.llm, meter=meter, grounding=deps.grounding)
        stage("checking_quotes")
        verdict = compose_verdict(claim, list(zip(stances, kept)), context, queries=queries, searched=searched,
                                  rejected=rejected + rr_rejected, now=deps.now())
        stage("scoring")
        return verdict
    except Exception as e:  # noqa: BLE001 — never let one claim sink the result
        log.warning("claim %s failed: %s", claim.claim_id, type(e).__name__)  # never log the claim text
        return error_verdict(claim, "ERROR", queries, searched)


def _fallback_claim(inp: InputText) -> Claim:
    text = " ".join(s.text for s in inp.segments).strip()
    first = (sentences(text) or [text])[0][:300]
    return Claim(claim_id="c1", text=first, span=first)


def run(req: CheckRequest, report: Callable[[Step], None], deps: Deps | None = None) -> CheckResult:
    deps = deps or Deps()
    stage = StageReporter(report)
    meter = CostMeter()

    try:
        inp = deps.read_input(req)
    except Exception:
        stage("reading", "We couldn't read that input")
        raise  # unreadable input is a job error (A shows a friendly message), not a verdict
    stage("reading")

    if inp.is_bill:
        meta, lines = deps.parse_bill(req)
        charges = deps.check_charges(meta, lines, None)  # TODO(A): pass CloudFront-Viewer-Country when exposed
        stage("pricing")
        return CheckResult(input_kind="bill", title=inp.title, charges=charges, bill_meta=meta, cost=meter.as_dict())

    try:
        found = find_claims(inp, client=deps.llm, meter=meter)
    except Exception as e:  # noqa: BLE001 — LLMError or anything unexpected: degrade, don't crash the job
        log.warning("claim extraction failed: %s", type(e).__name__)
        stage("finding_claims")
        return CheckResult(input_kind=inp.kind, title=inp.title,
                           verdicts=[error_verdict(_fallback_claim(inp), "ERROR")], cost=meter.as_dict())
    stage("finding_claims", f"Found {len(found)} claim{'s' if len(found) != 1 else ''} to check")

    if not found:
        return CheckResult(input_kind=inp.kind, title=inp.title,
                           verdicts=[error_verdict(_fallback_claim(inp), "NO_CHECKABLE_CLAIM")],
                           cost=meter.as_dict())

    ends_at = time.monotonic() + float(os.environ.get("FC_CLAIM_S") or load("engine")["deadlines_s"]["claim"])  # one shared deadline, not per wait
    pool = ThreadPoolExecutor(max_workers=min(CLAIM_WORKERS, len(found)))
    try:
        futures = [pool.submit(verify_claim, f, deps, meter, stage) for f in found]
        verdicts = []
        for f, fut in zip(found, futures, strict=True):
            try:
                verdicts.append(fut.result(timeout=max(0.0, ends_at - time.monotonic())))
            except FutureTimeout:
                log.warning("claim %s timed out", f.claim.claim_id)
                verdicts.append(error_verdict(f.claim, "TIMEOUT", make_queries(f.claim, f.llm_queries)))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return CheckResult(input_kind=inp.kind, title=inp.title, verdicts=verdicts, cost=meter.as_dict())
