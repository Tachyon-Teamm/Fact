"""Live official web search (ENGINE §4.3, D-024): Exa restricted to the allowlist, chunked like the corpus,
every fetched page snapshotted.

Exa's domain filter is a hard constraint, but we re-check every URL against our own tiers anyway: anything not
T1/T1b is rejected with reason `not_allowlisted` and never becomes a passage.

Never raises: a missing key, a timeout or a bad response gives fewer passages and a `rejected` entry.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

from backend.common.config import load
from backend.common.models import Passage
from backend.verify.tiers import host_of, publisher_for, search_domains, tier_for

log = logging.getLogger(__name__)

EXA_SEARCH = "https://api.exa.ai/search"
EXA_CONTENTS = "https://api.exa.ai/contents"
LOCAL_EVIDENCE = Path(__file__).resolve().parents[2] / ".cache" / "evidence"
CHUNK_WORDS, CHUNK_OVERLAP, CHUNKS_PER_PAGE = 250, 50, 6
_WORD = re.compile(r"\S+")
_HEADERS = {"User-Agent": "fact-check-engine/0.1"}  # generic: no personal info in outbound requests


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)  # Python 3.11+ parses a trailing Z
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def chunk(text: str) -> list[tuple[int, int]]:
    """(char_start, char_end) windows of ~250 words with 50 words of overlap."""
    words = list(_WORD.finditer(text))
    if not words:
        return []
    out, step, i = [], CHUNK_WORDS - CHUNK_OVERLAP, 0
    while True:
        window = words[i:i + CHUNK_WORDS]
        out.append((window[0].start(), window[-1].end()))
        if i + CHUNK_WORDS >= len(words):
            break
        i += step
    return out


def _overlap(text: str, terms: set[str]) -> float:
    if not terms:
        return 0.0
    words = set(re.findall(r"\w+", text.lower()))
    return len(terms & words) / len(terms)


def snapshot(text: str) -> str | None:
    """Archive a fetched page (D-024): S3 `evidence/{sha256}.txt` when BUCKET is set, else .cache/evidence/."""
    key = f"evidence/{sha256(text)}.txt"
    try:
        bucket = os.environ.get("BUCKET")
        if bucket:
            import boto3  # lazy: offline runs never need AWS

            boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=text.encode("utf-8"),
                                          ContentType="text/plain; charset=utf-8")
        else:
            LOCAL_EVIDENCE.mkdir(parents=True, exist_ok=True)
            ignore = LOCAL_EVIDENCE.parent / ".gitignore"
            if not ignore.exists():
                ignore.write_text("*\n")  # local snapshots must never be committed
            (LOCAL_EVIDENCE / f"{sha256(text)}.txt").write_text(text, encoding="utf-8")
        return key
    except Exception as e:  # noqa: BLE001 — a failed snapshot must not drop the evidence
        log.warning("snapshot failed: %s", type(e).__name__)
        return None


def page_to_passages(result: dict, query_terms: set[str], now: datetime) -> list[Passage]:
    url, text = result.get("url") or "", result.get("text") or ""
    tier = tier_for(url)
    if not text.strip() or tier not in ("T1", "T1b"):
        return []
    snap = snapshot(text)
    published = _parse_date(result.get("publishedDate"))
    title = (result.get("title") or "").strip() or host_of(url)
    spans = chunk(text)
    scored = sorted(spans, key=lambda se: -_overlap(text[se[0]:se[1]], query_terms))[:CHUNKS_PER_PAGE]
    out = []
    for start, end in scored:
        body = text[start:end]
        out.append(Passage(
            passage_id=sha256(body), url=url, domain=host_of(url), title=title, publisher=publisher_for(url),
            tier=tier, published_at=published, fetched_at=now, text=body, char_start=start, char_end=end,
            snapshot_key=snap, origin="web", score=round(_overlap(body, query_terms), 4),
        ))
    return out


def _terms(queries: list[str]) -> set[str]:
    return {w for q in queries for w in re.findall(r"\w+", q.lower()) if len(w) > 2}


def _collect(results: list[dict], queries: list[str], now: datetime, seen: set[str]
             ) -> tuple[list[Passage], list[dict]]:
    passages: list[Passage] = []
    rejected: list[dict] = []
    terms = _terms(queries)
    pages: list[dict] = []
    for r in results:
        url = r.get("url") or ""
        if not url or url in seen:
            continue
        seen.add(url)
        if tier_for(url) not in ("T1", "T1b"):
            rejected.append({"url": url, "reason": "not_allowlisted"})
            continue
        pages.append(r)
    if not pages:
        return passages, rejected
    # pages are chunked and snapshotted in parallel: one S3 write each would otherwise add up serially
    with ThreadPoolExecutor(max_workers=min(8, len(pages))) as pool:
        for r, got in zip(pages, pool.map(lambda r: page_to_passages(r, terms, now), pages)):
            if not got:
                rejected.append({"url": r.get("url"), "reason": "no_text"})
            passages.extend(got)
    return passages, rejected


def _exa(http: httpx.Client, url: str, body: dict) -> list[dict]:
    key = os.environ.get("EXA_API_KEY")
    if not key:
        raise RuntimeError("EXA_API_KEY not set")
    r = http.post(url, json=body, headers={**_HEADERS, "x-api-key": key})
    r.raise_for_status()
    return r.json().get("results", [])


def search_web(queries: list[str], *, http: httpx.Client | None = None, now: datetime | None = None
               ) -> tuple[list[Passage], list[dict]]:
    """Passages (origin="web") from allowlisted official pages, plus rejected items {url, reason}."""
    if not queries:
        return [], []
    now = now or datetime.now(UTC)
    cfg = load("engine")
    own = http is None
    http = http or httpx.Client(timeout=10.0)
    try:
        def one(q: str) -> list[dict]:
            return _exa(http, EXA_SEARCH, {
                "query": q, "numResults": cfg["web_results_per_query"], "includeDomains": search_domains(),
                "contents": {"text": {"maxCharacters": 30000}},
            })

        results: list[dict] = []
        rejected: list[dict] = []
        with ThreadPoolExecutor(max_workers=min(4, len(queries))) as pool:
            for q, fut in [(q, pool.submit(one, q)) for q in queries]:
                try:
                    results.extend(fut.result())
                except Exception as e:  # noqa: BLE001
                    log.warning("web search failed: %s", type(e).__name__)
                    rejected.append({"url": f"exa:{q}", "reason": f"search_error:{type(e).__name__}"})
        passages, rej = _collect(results, queries, now, set())
        return passages, rejected + rej
    finally:
        if own:
            http.close()


def fetch_pages(urls: list[str], queries: list[str], *, http: httpx.Client | None = None,
                now: datetime | None = None) -> tuple[list[Passage], list[dict]]:
    """Fetch specific official URLs (e.g. ones a fact-checker cites, ENGINE §4.4) into passages."""
    urls = [u for u in dict.fromkeys(urls) if tier_for(u) in ("T1", "T1b")]
    if not urls:
        return [], []
    now = now or datetime.now(UTC)
    own = http is None
    http = http or httpx.Client(timeout=10.0)
    try:
        results = _exa(http, EXA_CONTENTS, {"urls": urls[:5], "text": {"maxCharacters": 30000}})
        return _collect(results, queries, now, set())
    except Exception as e:  # noqa: BLE001
        log.warning("page fetch failed: %s", type(e).__name__)
        return [], [{"url": u, "reason": f"fetch_error:{type(e).__name__}"} for u in urls[:5]]
    finally:
        if own:
            http.close()
