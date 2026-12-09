"""Word-window chunker that keeps character offsets into the source text."""
import hashlib
import re
from urllib.parse import urlparse

from backend.common.models import Passage

_WORD = re.compile(r"\S+")


def _domain(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def chunk(record: dict, size: int = 250, overlap: int = 50) -> list[Passage]:
    """Split record["text"] into windows of `size` words, sharing `overlap` words.

    Passage.text is always record["text"][char_start:char_end].
    """
    text = record["text"]
    spans = [m.span() for m in _WORD.finditer(text)]
    if not spans:
        return []
    step = max(1, size - overlap)
    out: list[Passage] = []
    start = 0
    while True:
        end = min(start + size, len(spans))
        cs, ce = spans[start][0], spans[end - 1][1]
        ptxt = text[cs:ce]
        out.append(Passage(
            passage_id=hashlib.sha256(ptxt.encode()).hexdigest(),
            url=record["url"], domain=_domain(record["url"]),
            title=record["title"], publisher=record["publisher"], tier=record["tier"],
            published_at=record.get("published_at"), fetched_at=record["fetched_at"],
            text=ptxt, page=None, char_start=cs, char_end=ce, origin="corpus", score=0.0))
        if end >= len(spans):
            break
        start += step
        # A final window that adds no new words beyond the previous one is redundant
        # (cannot happen here since we stop once end reaches the last word).
    return out
