"""OWNER: B. Public interface: search the Official Corpus. Replace the stub body; keep the signature."""

from backend.common.models import Passage
from backend.search.index import get_index


def search_corpus(query: str, k: int = 30) -> list[Passage]:
    """Hybrid BM25 + Titan V2, fused by RRF (ENGINE §4.2). Best first; Passage.score = fused score."""
    index = get_index()
    return index.search(query, k) if index else []
