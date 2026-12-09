import hashlib
from pathlib import Path

import pytest

from backend.search.crawl import extract_record, tier_for

PAGES = Path(__file__).parent / "pages"


@pytest.mark.parametrize("url,expected", [
    ("pib.gov.in/x", "T1"),
    ("https://www.who.int/x", "T1"),
    ("www.who.int/x", "T1"),
    ("https://pubmed.ncbi.nlm.nih.gov/1", "T1b"),
    ("https://pib.gov.in:443/x", "T1"),
    ("wikipedia.org/x", None),
    ("evilgov.in.com", None),
    ("https://evilpib.gov.in.example.com/x", None),
])
def test_tier_for(url, expected):
    assert tier_for(url) == expected


def test_extract_record():
    html = (PAGES / "pib_sample.html").read_text()
    rec = extract_record("https://pib.gov.in/fc/1", html, "PIB")
    assert rec["text"].strip()
    assert "free laptops" in rec["text"]
    assert rec["title"].startswith("PIB Fact Check")
    assert rec["sha256"] == hashlib.sha256(rec["text"].encode()).hexdigest()
    assert rec["tier"] == "T1" and rec["publisher"] == "PIB"
    assert rec["url"] == "https://pib.gov.in/fc/1"
    assert rec["fetched_at"].endswith("Z") or "+00:00" in rec["fetched_at"]
    assert set(rec) >= {"doc_id", "url", "title", "publisher", "tier",
                        "published_at", "fetched_at", "sha256", "text"}


def test_extract_record_rejects_non_allowlisted_and_empty():
    html = (PAGES / "pib_sample.html").read_text()
    assert extract_record("https://wikipedia.org/x", html, "W") is None
    assert extract_record("https://pib.gov.in/x", "<html><body></body></html>", "PIB") is None


# ---- offline tests for fetcher / crawl (httpx.MockTransport, injected clock) ----
import io
import json

import httpx

from backend.search import crawl as C

_RealFetcher = C._Fetcher


def _fetcher(handler, clock=None, sleeps=None):
    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": C.USER_AGENT})
    kw = {}
    if clock is not None:
        kw = {"clock": clock, "sleep": sleeps.append}
    return _RealFetcher(client, **kw)


def _html(body):
    return httpx.Response(200, headers={"content-type": "text/html"}, text=f"<html><head><title>T</title></head><body><article>{body}</article></body></html>")


LONG = "Official guidance paragraph about public health and safety measures. " * 6


def test_no_date_page_gives_none_published_at():
    html = f"<html><head><title>T</title></head><body><article><p>{LONG}</p></article></body></html>"
    assert extract_record("https://www.who.int/x", html, "WHO")["published_at"] is None


def test_page_date_in_past_kept():
    html = f'<html><head><title>T</title><meta name="date" content="2020-03-04"></head><body><article><p>{LONG}</p></article></body></html>'
    assert extract_record("https://www.who.int/x", html, "WHO")["published_at"].startswith("2020-03-04")


def test_fix_dates(tmp_path):
    p = tmp_path / "d.jsonl"
    rows = [{"published_at": "2026-12-09", "fetched_at": "2026-12-09T10:00:00Z", "text": "a", "sha256": "h"},
            {"published_at": "2020-01-01", "fetched_at": "2026-12-09T10:00:00Z", "text": "b", "sha256": "i"}]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    assert C.fix_dates(p) == 1
    out = [json.loads(l) for l in p.read_text().splitlines()]
    assert out[0]["published_at"] is None and out[0]["text"] == "a" and out[0]["sha256"] == "h"
    assert out[1]["published_at"] == "2020-01-01"


def test_rate_key_shared_across_www():
    assert C._rate_key("https://rbi.org.in/a") == C._rate_key("https://www.rbi.org.in/b")
    assert C._rate_key("https://www.who.int/a") != C._rate_key("https://www.rbi.org.in/a")


def test_rate_limit_two_per_second_shared_bucket():
    t = [0.0]
    sleeps = []

    def sleep(d):
        sleeps.append(d)
        t[0] += d

    f = _RealFetcher(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))),
                   clock=lambda: t[0], sleep=sleep)
    for u in ["https://rbi.org.in/1", "https://www.rbi.org.in/2", "https://rbi.org.in/3"]:
        f._wait(u)
    assert sleeps == [0.5, 0.5]  # 0.0 immediate, then spaced 0.5s even across www/non-www


def test_user_agent_sent():
    seen = []

    def h(req):
        seen.append(req.headers["user-agent"])
        return httpx.Response(404)

    _fetcher(h).get("https://www.who.int/x")
    assert set(seen) == {"FactCheckBot/0.1"}


def test_robots_disallow_blocks_fetch():
    hits = []

    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        hits.append(req.url.path)
        return _html(LONG)

    f = _fetcher(h)
    assert f.get("https://www.who.int/private/a") is None
    assert f.get("https://www.who.int/public/a") is not None
    assert hits == ["/public/a"]


def test_robots_403_disallows_all_and_404_allows_all():
    f = _fetcher(lambda r: httpx.Response(403) if r.url.path == "/robots.txt" else _html(LONG))
    assert f.get("https://www.who.int/a") is None
    f = _fetcher(lambda r: httpx.Response(404) if r.url.path == "/robots.txt" else _html(LONG))
    assert f.get("https://www.who.int/a") is not None


def test_redirect_to_non_allowlisted_host_not_fetched():
    hosts = []

    def h(req):
        hosts.append(req.url.host)
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "https://evil.example.com/x"})

    assert _fetcher(h).get("https://www.who.int/a") is None
    assert "evil.example.com" not in hosts


def test_redirect_within_allowlist_followed_with_robots_check():
    def h(req):
        if req.url.host == "www.who.int" and req.url.path == "/robots.txt":
            return httpx.Response(404)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /")
        if req.url.path == "/a":
            return httpx.Response(301, headers={"location": "https://www.rbi.org.in/b"})
        return _html(LONG)

    f = _fetcher(h)
    assert f.get("https://www.who.int/a") is None  # target robots forbids
    assert _fetcher(lambda r: httpx.Response(404) if r.url.path == "/robots.txt" else
                    (httpx.Response(301, headers={"location": "/b"}) if r.url.path == "/a" else _html(LONG))
                    ).get("https://www.who.int/a").status_code == 200


def test_redirect_loop_bounded():
    f = _fetcher(lambda r: httpx.Response(404) if r.url.path == "/robots.txt"
                 else httpx.Response(302, headers={"location": "/a"}))
    assert f.get("https://www.who.int/a") is None


def _make_pdf(text):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    w = PdfWriter()
    page = w.add_blank_page(612, 792)
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = w._add_object(stream)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_pdf_record():
    data = _make_pdf("Official circular about investor protection. " * 8)
    rec = C.pdf_record("https://www.sebi.gov.in/a.pdf", data, "SEBI")
    assert "investor protection" in rec["text"]
    assert rec["sha256"] == hashlib.sha256(rec["text"].encode()).hexdigest()
    assert rec["published_at"] is None
    assert C.pdf_record("https://example.com/a.pdf", data, "X") is None


def test_crawl_bfs_prefix_domain_dedupe(tmp_path, monkeypatch):
    pages = {
        "/start": f'<a href="/ok/1">a</a><a href="/ok/2">b</a><a href="/other/3">c</a>'
                  f'<a href="https://evil.example.com/ok/4">d</a><a href="https://www.rbi.org.in/ok/5">e</a>'
                  f'<p>{LONG} start</p>',
        "/ok/1": f"<p>{LONG} one</p>",
        "/ok/2": f"<p>{LONG} one</p>",          # duplicate text of /ok/1
        "/other/3": f"<p>{LONG} excluded by prefix</p>",
    }
    requested = []

    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        requested.append(f"{req.url.host}{req.url.path}")
        body = pages.get(req.url.path)
        return _html(body) if body else httpx.Response(404)

    monkeypatch.setattr(C, "_Fetcher", lambda: _fetcher(h, clock=lambda: 1e9, sleeps=[]))
    monkeypatch.setattr(C, "MIN_INTERVAL", 0)
    src = tmp_path / "s.json"
    src.write_text(json.dumps([{"publisher": "WHO", "seeds": ["https://www.who.int/start"],
                                "link_prefixes": ["who.int/ok/", "who.int/start"], "max_pages": 10}]))
    out = tmp_path / "docs.jsonl"
    assert C.crawl(src, out, 50) == 2  # start + one of the duplicate pair
    recs = [json.loads(l) for l in out.read_text().splitlines()]
    assert len({r["sha256"] for r in recs}) == len(recs)
    assert all(tier_for(r["url"]) for r in recs)
    assert not any("evil" in u or "rbi" in u or "other" in u for u in requested)
    assert not (tmp_path / "docs.jsonl.tmp").exists()
