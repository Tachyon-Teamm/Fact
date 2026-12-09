"""Fetch a web page and extract its main text."""

import httpx
import trafilatura

from backend.common.models import InputText, Segment
from backend.ingest.text import segments_from

USER_AGENT = "FactCheckBot/0.1"
TIMEOUT_S = 15.0
MAX_BYTES = 5_000_000


def _error(url: str, msg: str) -> InputText:
    return InputText(kind="url", source_url=url, segments=[Segment(seg_id="error", text=msg)])


def read_url(url: str, client: httpx.Client | None = None) -> InputText:
    if not url.lower().startswith(("http://", "https://")):
        return _error(url, "Only http and https links can be read.")
    own = client is None
    c = client or httpx.Client(follow_redirects=True, timeout=TIMEOUT_S)
    try:
        r = c.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
        if r.status_code >= 400:
            return _error(url, f"Could not read this page (HTTP {r.status_code}).")
        html = r.text[:MAX_BYTES]
    except Exception:
        return _error(url, "Could not read this page (network error or timeout).")
    finally:
        if own:
            c.close()
    try:
        body = trafilatura.extract(html, include_comments=False, include_tables=False)
        meta = trafilatura.extract_metadata(html)
    except Exception:
        body, meta = None, None
    if not body:
        return _error(url, "Could not find readable text on this page.")
    return InputText(
        kind="url",
        title=getattr(meta, "title", None),
        source_url=url,
        segments=segments_from(body),
    )
