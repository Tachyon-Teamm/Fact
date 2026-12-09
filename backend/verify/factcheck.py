"""Google Fact Check Tools: context and leads, never scored (ENGINE §4.4).

Results become `context_sources` (tier CTX, weight 0). A review published on an official domain (for example a
PIB Fact Check post) is a LEAD: its URL is fetched and its text goes through stance + quote checks like any other
official page. That way a fact-checker can lead us to proof without being the proof.
"""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime

import httpx

from backend.common.models import Citation, Stance
from backend.verify.tiers import host_of, tier_for

log = logging.getLogger(__name__)

ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
_REFUTE = ("false", "fake", "misleading", "incorrect", "wrong", "hoax", "untrue", "not true", "no evidence",
           "pants on fire", "scam", "baseless", "distorted", "fabricated", "altered", "satire", "manipulated",
           "missing context", "unproven", "mostly false", "partly false", "half true")
_SUPPORT = ("true", "correct", "accurate", "mostly true")


def rating_stance(rating: str) -> Stance:
    r = rating.lower().strip()
    if any(w in r for w in _REFUTE):
        return "REFUTES"
    if any(w in r for w in _SUPPORT):
        return "SUPPORTS"
    return "NOT_ENOUGH_INFO"


def _date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)  # Python 3.11+ parses a trailing Z
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def parse(payload: dict, limit: int = 5) -> list[Citation]:
    out: list[Citation] = []
    seen: set[str] = set()
    for c in payload.get("claims", []):
        for rv in c.get("claimReview", []):
            url = rv.get("url")
            rating = (rv.get("textualRating") or "").strip()
            if not url or url in seen or not rating:
                continue
            seen.add(url)
            pub = rv.get("publisher") or {}
            out.append(Citation(
                n=0, url=url, deep_link=url, domain=host_of(url), publisher=pub.get("name") or host_of(url),
                title=rv.get("title") or c.get("text") or "", quote=rating,
                published_at=_date(rv.get("reviewDate")), stance=rating_stance(rating), tier="CTX",
            ))
            if len(out) >= limit:
                return out
    return out


def search_factchecks(claim_text: str, *, http: httpx.Client | None = None) -> list[Citation]:
    """Fact-checker ratings for the claim (tier CTX). Never raises: a failure returns []."""
    key = os.environ.get("GOOGLE_FACTCHECK_API_KEY")
    if not key or not claim_text.strip():
        return []
    own = http is None
    http = http or httpx.Client(timeout=6.0)
    try:
        r = http.get(ENDPOINT, params={"query": claim_text[:200], "languageCode": "en", "pageSize": 10,
                                       "key": key})
        r.raise_for_status()
        return parse(r.json())
    except Exception as e:  # noqa: BLE001
        log.warning("fact-check lookup failed: %s", type(e).__name__)
        return []
    finally:
        if own:
            http.close()


def official_leads(citations: list[Citation]) -> list[str]:
    """Review URLs that live on an official domain (e.g. pib.gov.in): fetch these as evidence."""
    return [c.url for c in citations if tier_for(c.url) in ("T1", "T1b")]
