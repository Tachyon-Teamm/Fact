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
    if os.environ.get("FC_LOCAL"):
        if os.environ.get("FC_WEB_SEARCH") == "off":
            return [], []  # local mode, offline: the official corpus on disk only
        return search_web_free(queries, now=now)  # keyless DuckDuckGo from this PC's own connection
    if not os.environ.get("EXA_API_KEY"):
        return search_web_free(queries, now=now)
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


# --- Free fallback (demo): Gemini + Google Search grounding finds URLs; B's SSRF-safe reader fetches them. ---
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_SEARCH_QUERIES = 2  # free-tier quota: at most 2 grounded searches per claim


def _gemini_urls(query: str, http: httpx.Client) -> list[str]:
    from backend.verify.llm import model_id

    sites = ", ".join(search_domains()[:12])
    body = {"contents": [{"parts": [{"text": (
                "Search the web for official government, WHO or scientific sources about: " + query
                + f". Prefer these sites: {sites}. Answer in one sentence.")}]}],
            "tools": [{"google_search": {}}]}
    r = http.post(GEMINI_URL.format(model=model_id()), json=body,
                  headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    r.raise_for_status()
    cand = (r.json().get("candidates") or [{}])[0]
    chunks = (cand.get("groundingMetadata") or {}).get("groundingChunks") or []
    out = []
    for c in chunks:
        uri = (c.get("web") or {}).get("uri")
        if not uri:
            continue
        try:  # grounding links are Google redirects: follow to the real page URL
            uri = str(http.head(uri, follow_redirects=False).headers.get("location") or uri)
        except Exception:  # noqa: BLE001
            continue
        out.append(uri)
    return out


def _read_page(url: str) -> dict | None:
    from backend.ingest.url import read_url

    doc = read_url(url)
    segs = [s.text for s in doc.segments if s.seg_id != "error"]
    if not segs:
        return None
    return {"url": url, "text": " ".join(segs), "title": doc.title or "", "publishedDate": None}


def _ddg_urls(query: str, http: httpx.Client) -> list[str]:
    """Keyless DuckDuckGo HTML search; result links carry the real URL in `uddg`."""
    from urllib.parse import parse_qs, urlparse

    r = http.post("https://html.duckduckgo.com/html/", data={"q": query},
                  headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=True)
    r.raise_for_status()
    out = []
    for link in re.findall(r'class="result__a" href="([^"]+)"', r.text):
        real = parse_qs(urlparse(link.replace("&amp;", "&")).query).get("uddg")
        out.append(real[0] if real else link)
    return out


def search_web_free(queries: list[str], *, now: datetime) -> tuple[list[Passage], list[dict]]:
    """Demo web search without Exa: DuckDuckGo (no key), plus Gemini Google Search when a key has quota."""
    http = httpx.Client(timeout=15.0)
    rejected: list[dict] = []
    urls: list[str] = []
    try:
        for q in queries[:GEMINI_SEARCH_QUERIES]:
            for hint in (" site:gov.in OR site:who.int OR site:nic.in OR site:org.in", ""):
                try:
                    urls.extend(_ddg_urls(q + hint, http))
                except Exception as e:  # noqa: BLE001
                    log.warning("ddg search failed: %s", type(e).__name__)
                    rejected.append({"url": f"ddg:{q}", "reason": f"search_error:{type(e).__name__}"})
            if not os.environ.get("FC_GEMINI_SEARCH"):  # free-tier grounding quota is tiny: opt-in only
                continue
            try:
                urls.extend(_gemini_urls(q, http))
            except Exception as e:  # noqa: BLE001
                from backend.verify.llm import _http_detail

                log.warning("gemini search failed: %s %s", type(e).__name__, _http_detail(e))
                rejected.append({"url": f"gemini:{q}", "reason": f"search_error:{type(e).__name__}"})
    finally:
        http.close()
    urls = list(dict.fromkeys(urls))
    allowed = [u for u in urls if tier_for(u) in ("T1", "T1b")]
    rejected += [{"url": u, "reason": "not_allowlisted"} for u in urls if u not in allowed]
    allowed = allowed[:6]
    if not allowed:
        return [], rejected
    with ThreadPoolExecutor(max_workers=len(allowed)) as pool:
        pages = list(pool.map(lambda u: _safe_read(u), allowed))
    results = [p for p in pages if p]
    rejected += [{"url": u, "reason": "no_text"} for u, p in zip(allowed, pages) if not p]
    passages, rej = _collect(results, queries, now, set())
    return passages, rejected + rej


def _safe_read(url: str) -> dict | None:
    try:
        return _read_page(url)
    except Exception:  # noqa: BLE001
        return None
