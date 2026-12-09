"""Source tiers from config/source_weights.json (ENGINE §4.5). C's own copy; B has its own (no cross-imports).

A domain entry matches the host or any subdomain. The longest matching entry wins, so
`pubmed.ncbi.nlm.nih.gov` is T1b (its own entry) and not T1 (the bare `gov` entry).
"""

from __future__ import annotations

from urllib.parse import urlparse

from backend.common.config import load
from backend.common.models import Tier

KNOWN_PUBLISHERS = {
    "pib.gov.in": "PIB", "who.int": "WHO", "mohfw.gov.in": "MoHFW", "icmr.gov.in": "ICMR",
    "nppa.gov.in": "NPPA", "cdsco.gov.in": "CDSCO", "rbi.org.in": "RBI", "sebi.gov.in": "SEBI",
    "mospi.gov.in": "MoSPI", "myscheme.gov.in": "myScheme", "janaushadhi.gov.in": "PMBJP (Jan Aushadhi)",
    "egazette.gov.in": "Gazette of India", "indiacode.nic.in": "India Code", "cbic.gov.in": "CBIC",
    "pubmed.ncbi.nlm.nih.gov": "PubMed", "un.org": "United Nations",
}


def host_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return host.removeprefix("www.")


def _matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def tier_for(url: str) -> Tier | None:
    host = host_of(url)
    if not host:
        return None
    cfg = load("source_weights")
    best: tuple[int, Tier] | None = None
    for tier in ("T1", "T1b", "CTX"):
        for d in cfg.get(tier, []):
            if _matches(host, d.lower()) and (best is None or len(d) > best[0]):
                best = (len(d), tier)
    return best[1] if best else None


def publisher_for(url: str) -> str:
    host = host_of(url)
    for d, name in sorted(KNOWN_PUBLISHERS.items(), key=lambda kv: -len(kv[0])):
        if _matches(host, d):
            return name
    return host


def search_domains() -> list[str]:
    """Domains for the web search provider: T1 + T1b, dotted entries only (no bare TLDs).

    Each entry is sent as `d` and `*.d`: Exa documents the wildcard as the way to include subdomains, so
    `gov.in` alone might not cover pib.gov.in or a ministry site we haven't listed by name.
    """
    cfg = load("source_weights")
    out: list[str] = []
    for d in cfg.get("T1", []) + cfg.get("T1b", []):
        if "." in d:
            out += [d, f"*.{d}"]
    return list(dict.fromkeys(out))
