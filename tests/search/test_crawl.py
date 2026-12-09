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
