"""OWNER: B. Public interface: search the Official Corpus. Replace the stub body; keep the signature."""

from backend.common.models import Passage
from backend.common.samples import sample_passages


def search_corpus(query: str, k: int = 30) -> list[Passage]:
    """Hybrid BM25 + Titan V2, fused by RRF (ENGINE §4.2). Best first; Passage.score = fused score."""
    return sample_passages()[:k]  # STUB
