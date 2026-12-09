import json

import httpx

from backend.verify import web
from backend.verify.factcheck import official_leads, parse, rating_stance, search_factchecks
from backend.verify.tiers import publisher_for, search_domains, tier_for
from backend.verify.web import chunk, fetch_pages, search_web

from .fakes import NOW

PIB_TEXT = ("PIB Fact Check. " + "Background words about schemes and welfare. " * 60 +
            "A claim is circulating that the Government is giving Rs 5000 to every woman. "
            "This claim is fake. No such scheme has been announced by the Government of India.")


# ---------- tiers ----------
def test_tiers_longest_match_wins():
    assert tier_for("https://pib.gov.in/x") == "T1"
    assert tier_for("https://www.mohfw.gov.in/x") == "T1"
    assert tier_for("https://pubmed.ncbi.nlm.nih.gov/123") == "T1b"  # not T1 via the bare "gov" entry
    assert tier_for("https://www.cdc.gov/x") == "T1"
    assert tier_for("https://en.wikipedia.org/wiki/X") == "CTX"
    assert tier_for("https://example-blog.com/post") is None
    assert tier_for("https://evilgov.in.example.com/x") is None
    assert tier_for("not a url") is None


def test_search_domains_excludes_bare_tlds_and_publisher_names():
    domains = search_domains()
    assert "gov" not in domains and "*.gov" not in domains
    assert {"pib.gov.in", "gov.in", "*.gov.in"} <= set(domains) and len(domains) == len(set(domains))
    assert publisher_for("https://www.who.int/news") == "WHO"


# ---------- chunking ----------
def test_chunk_windows_overlap_and_cover_the_text():
    text = " ".join(f"w{i}" for i in range(600))
    spans = chunk(text)
    assert spans[0][0] == 0 and spans[-1][1] == len(text)
    assert len(text[spans[0][0]:spans[0][1]].split()) == 250
    assert len(spans) == 3  # 0–249, 200–449, 400–599
    assert chunk("") == []


# ---------- Exa (mocked HTTP) ----------
def _exa_transport(results, seen_bodies=None):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "test-key"
        body = json.loads(request.content)
        if seen_bodies is not None:
            seen_bodies.append(body)
        return httpx.Response(200, json={"results": results})
    return httpx.MockTransport(handler)


def test_search_web_builds_passages_and_rejects_non_allowlisted(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "test-key")
    bodies: list[dict] = []
    results = [
        {"url": "https://pib.gov.in/fc/1", "title": "PIB Fact Check", "publishedDate": "2026-03-14T00:00:00Z",
         "text": PIB_TEXT},
        {"url": "https://example-blog.com/post", "title": "Blog", "text": "Rs 5000 for every woman!"},
    ]
    http = httpx.Client(transport=_exa_transport(results, bodies))
    passages, rejected = search_web(["Rs 5000 every woman scheme"], http=http, now=NOW)

    assert {"url": "https://example-blog.com/post", "reason": "not_allowlisted"} in rejected
    assert passages and all(p.origin == "web" and p.tier == "T1" and p.domain == "pib.gov.in" for p in passages)
    p = passages[0]
    assert p.fetched_at == NOW and p.published_at.year == 2026
    assert p.snapshot_key and p.snapshot_key.startswith("evidence/")
    assert "No such scheme" in p.text  # the most query-relevant chunk ranks first
    assert PIB_TEXT[p.char_start:p.char_end] == p.text
    assert bodies[0]["includeDomains"] and "contents" in bodies[0]
    assert (web.LOCAL_EVIDENCE / p.snapshot_key.split("/")[1]).exists()


def test_search_web_without_key_never_raises(monkeypatch):
    from backend.verify import web

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def down(q, http):
        raise RuntimeError("offline")

    monkeypatch.setattr(web, "_ddg_urls", down)
    passages, rejected = search_web(["anything here"], now=NOW)
    assert passages == [] and rejected[0]["reason"].startswith("search_error")


def test_fetch_pages_only_fetches_official_urls(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "test-key")
    http = httpx.Client(transport=_exa_transport([{"url": "https://pib.gov.in/fc/1", "text": PIB_TEXT}]))
    passages, _ = fetch_pages(["https://pib.gov.in/fc/1", "https://boomlive.in/x"], ["rs 5000 women"],
                              http=http, now=NOW)
    assert passages and passages[0].url == "https://pib.gov.in/fc/1"
    assert fetch_pages(["https://boomlive.in/x"], ["q"], now=NOW) == ([], [])


# ---------- Google Fact Check ----------
FC_PAYLOAD = {"claims": [{
    "text": "Govt giving Rs 5000 to every woman",
    "claimReview": [
        {"publisher": {"name": "PIB Fact Check", "site": "pib.gov.in"}, "url": "https://pib.gov.in/fc/1",
         "title": "Fake scheme", "reviewDate": "2026-03-14T00:00:00Z", "textualRating": "Fake"},
        {"publisher": {"name": "BOOM"}, "url": "https://www.boomlive.in/x", "textualRating": "False"},
    ]}]}


def test_factcheck_maps_to_ctx_citations_and_official_leads():
    cites = parse(FC_PAYLOAD)
    assert [c.tier for c in cites] == ["CTX", "CTX"]
    assert cites[0].stance == "REFUTES" and cites[0].quote == "Fake" and cites[0].publisher == "PIB Fact Check"
    assert official_leads(cites) == ["https://pib.gov.in/fc/1"]


def test_factcheck_http(monkeypatch):
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "k")
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=FC_PAYLOAD)))
    assert len(search_factchecks("Rs 5000 every woman", http=http)) == 2
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    assert search_factchecks("Rs 5000 every woman", http=bad) == []
    monkeypatch.delenv("GOOGLE_FACTCHECK_API_KEY")
    assert search_factchecks("x") == []


def test_rating_stance():
    assert rating_stance("Mostly False") == "REFUTES"
    assert rating_stance("Untrue") == "REFUTES"
    assert rating_stance("True") == "SUPPORTS"
    assert rating_stance("Explainer") == "NOT_ENOUGH_INFO"


def test_gemini_fallback_keeps_only_allowlisted(monkeypatch):
    from datetime import UTC, datetime

    from backend.verify import web

    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("FC_GEMINI_SEARCH", "1")
    monkeypatch.setattr(web, "_gemini_urls", lambda q, http: ["https://www.who.int/x", "https://blog.example.com/y"])
    monkeypatch.setattr(web, "_ddg_urls", lambda q, http: [])
    monkeypatch.setattr(web, "_read_page", lambda u: {"url": u, "text": "pepper does not prevent covid " * 20,
                                                      "title": "WHO", "publishedDate": None})
    monkeypatch.setattr(web, "snapshot", lambda text: None)
    ps, rej = web.search_web(["pepper covid"], now=datetime(2026, 1, 1, tzinfo=UTC))
    assert ps and all(p.url == "https://www.who.int/x" for p in ps)
    assert {"url": "https://blog.example.com/y", "reason": "not_allowlisted"} in rej
