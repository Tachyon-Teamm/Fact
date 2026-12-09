"""Official corpus crawler: allowlisted domains only -> data/corpus/docs.jsonl."""
from __future__ import annotations

import argparse
import hashlib
import html as html_mod
import io
import json
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import trafilatura

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = ROOT / "config" / "source_weights.json"
USER_AGENT = "FactCheckBot/0.1"
MIN_INTERVAL = 0.5  # 2 requests/second per domain
MIN_TEXT = 200
MAX_TEXT = 40_000
TIMEOUT = 15
SOURCE_BUDGET = 480  # seconds of wall time per source, so one slow site cannot stall the crawl


def _load_domains() -> list[tuple[str, str]]:
    w = json.loads(WEIGHTS.read_text())
    pairs = [(d.lower(), t) for t in ("T1", "T1b") for d in w.get(t, [])]
    return sorted(pairs, key=lambda p: -len(p[0]))  # longest (most specific) first


_DOMAINS = _load_domains()


def _host(url: str) -> str:
    if "//" not in url:
        url = "//" + url
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _match(url: str):
    host = _host(url)
    for dom, tier in _DOMAINS:
        if host == dom or host.endswith("." + dom):
            return dom, tier
    return None


def tier_for(url: str):
    m = _match(url)
    return m[1] if m else None


def _rate_key(url: str) -> str:
    """Rate-limit bucket: matched allowlist domain, so rbi.org.in and www.rbi.org.in share one."""
    m = _match(url)
    return m[0] if m else _host(url)


def extract_record(url: str, html: str, publisher: str) -> dict | None:
    tier = tier_for(url)
    if tier is None:
        return None
    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True)
    if not text or len(text.strip()) < MIN_TEXT:
        return None
    meta = trafilatura.extract_metadata(html, default_url=url, extensive=False)
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = html_mod.unescape(" ".join(m.group(1).split())) if m else ""
    title = title or (meta.title if meta and meta.title else "") or ""
    published = meta.date if meta and meta.date else None
    if published and published[:10] >= datetime.now(timezone.utc).date().isoformat():
        published = None  # trafilatura falls back to "today" when the page shows no date
    return _record(url, title, publisher, tier, published, text)


def _record(url, title, publisher, tier, published, text) -> dict | None:
    text = text.strip()[:MAX_TEXT]
    if len(text) < MIN_TEXT:
        return None
    return {
        "doc_id": hashlib.sha256(url.encode()).hexdigest()[:16],
        "url": url,
        "title": title.strip(),
        "publisher": publisher,
        "tier": tier,
        "published_at": published,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "text": text,
    }


def pdf_record(url: str, data: bytes, publisher: str) -> dict | None:
    tier = tier_for(url)
    if tier is None:
        return None
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    parts = []
    for page in reader.pages[:30]:
        parts.append(page.extract_text() or "")
        if sum(map(len, parts)) > MAX_TEXT:
            break
    title = (reader.metadata.title if reader.metadata and reader.metadata.title else "") or url.rsplit("/", 1)[-1]
    return _record(url, title, publisher, tier, None, "\n".join(parts))


class _Fetcher:
    """Per-domain rate limit + robots.txt + allowlist on every redirect hop, shared by all threads."""

    MAX_HOPS = 5

    def __init__(self, client: httpx.Client | None = None, clock=time.monotonic, sleep=time.sleep):
        self.client = client or httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        self._clock, self._sleep = clock, sleep
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._lock = threading.Lock()

    def _wait(self, url: str):
        key = _rate_key(url)
        with self._lock:
            now = self._clock()
            at = max(now, self._last.get(key, -MIN_INTERVAL) + MIN_INTERVAL)
            self._last[key] = at
        if at > now:
            self._sleep(at - now)

    def allowed(self, url: str) -> bool:
        sp = urlsplit(url)
        base = f"{sp.scheme}://{sp.netloc}"
        with self._lock:
            known = base in self._robots
        if not known:
            rp = RobotFileParser()
            try:
                self._wait(base)
                r = self.client.get(base + "/robots.txt")
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                elif r.status_code in (401, 403):
                    rp.disallow_all = True  # same convention as urllib.robotparser.read()
                else:
                    rp = None
            except Exception:
                rp = None
            with self._lock:
                self._robots[base] = rp
        with self._lock:
            rp = self._robots[base]
        return rp is None or rp.can_fetch(USER_AGENT, url)

    def get(self, url: str):
        for _ in range(self.MAX_HOPS + 1):
            if not tier_for(url) or not self.allowed(url):
                return None
            self._wait(url)
            try:
                r = self.client.get(url)
            except Exception:
                return None
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            return r if r.status_code == 200 else None
        return None


def _links(html: str, base: str) -> list[str]:
    out = []
    for m in re.finditer(r'href\s*=\s*["\']([^"\'#][^"\']*)["\']', html, re.I):
        href = m.group(1).strip()
        if href.startswith(("mailto:", "javascript:", "tel:")):
            continue
        out.append(urldefrag(urljoin(base, href))[0])
    return out


def _crawl_source(src: dict, fetcher: _Fetcher, cap: int, emit, log) -> int:
    publisher = src["publisher"]
    seed_hosts = {_host(s) for s in src["seeds"]}
    prefixes = [p.lower() for p in src.get("link_prefixes", [])]
    limit = min(cap, src.get("max_pages", cap))
    queue = deque(src["seeds"])
    seen = set(queue)
    fetched = kept = 0
    t0 = time.monotonic()
    while queue and fetched < limit and time.monotonic() - t0 < SOURCE_BUDGET:
        url = queue.popleft()
        if not tier_for(url):
            continue
        r = fetcher.get(url)
        fetched += 1
        if r is None:
            continue
        ctype = r.headers.get("content-type", "").lower()
        try:
            if "pdf" in ctype or url.lower().split("?")[0].endswith(".pdf"):
                rec = pdf_record(str(r.url), r.content, publisher)
                links = []
            elif "html" in ctype:
                rec = extract_record(str(r.url), r.text, publisher)
                links = _links(r.text, str(r.url))
            else:
                continue
        except Exception:
            continue
        if rec and emit(rec):
            kept += 1
        for ln in links:
            if ln in seen or not ln.startswith("http"):
                continue
            h = _host(ln)
            if not any(h == sh or h.endswith("." + sh) for sh in seed_hosts):
                continue
            bare = ln.split("://", 1)[1].removeprefix("www.").lower()
            if prefixes and not any(bare.startswith(p) for p in prefixes):
                continue
            seen.add(ln)
            queue.append(ln)
    log(f"{publisher}: fetched={fetched} kept={kept}")
    return kept


def crawl(sources_path, out_path, max_pages: int = 1500) -> int:
    sources = json.loads(Path(sources_path).read_text())
    if isinstance(sources, dict):
        sources = sources["sources"]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fetcher = _Fetcher()
    seen_hashes: set[str] = set()
    lock = threading.Lock()
    counts: dict[str, int] = {}
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    with tmp.open("w") as f:
        def emit(rec):
            with lock:
                if rec["sha256"] in seen_hashes:
                    return False
                seen_hashes.add(rec["sha256"])
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                counts[rec["publisher"]] = counts.get(rec["publisher"], 0) + 1
                return True

        def log(msg):
            print(msg, flush=True)

        with ThreadPoolExecutor(max_workers=len(sources)) as ex:
            list(ex.map(lambda s: _crawl_source(s, fetcher, max_pages, emit, log), sources))
    tmp.replace(out_path)  # a failed crawl never truncates an existing corpus
    total = sum(counts.values())
    print(f"total={total} per_publisher={counts}")
    return total


def fix_dates(path) -> int:
    """Null published_at where it equals the fetch day (trafilatura 'today' fallback). Text/sha256 untouched."""
    path = Path(path)
    rows, n = [], 0
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if r.get("published_at") and r["published_at"][:10] == r["fetched_at"][:10]:
            r["published_at"] = None
            n += 1
        rows.append(json.dumps(r, ensure_ascii=False))
    path.write_text("\n".join(rows) + "\n")
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default=str(ROOT / "data/corpus/sources.json"))
    ap.add_argument("--out", default=str(ROOT / "data/corpus/docs.jsonl"))
    ap.add_argument("--max-pages", type=int, default=1500, help="cap per source")
    ap.add_argument("--fix-dates", action="store_true", help="repair published_at in --out, no crawl")
    a = ap.parse_args()
    if a.fix_dates:
        print(f"nulled published_at on {fix_dates(a.out)} records")
        return
    crawl(a.sources, a.out, a.max_pages)


if __name__ == "__main__":
    main()
