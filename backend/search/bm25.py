"""BM25 over passages (rank_bm25.BM25Okapi)."""
import unicodedata

from rank_bm25 import BM25Okapi

from backend.common.models import Passage


def tokenize(text: str) -> list[str]:
    """Lowercase; keep letters, digits and combining marks (Devanagari matras); drop the rest."""
    out, cur = [], []
    for ch in text.lower():
        if unicodedata.category(ch)[0] in "LNM":
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


class Bm25:
    def __init__(self, passages: list[Passage]):
        self.passages = passages
        self._bm25 = BM25Okapi([tokenize(p.text) or [""] for p in passages]) if passages else None

    def top(self, query: str, k: int) -> list[tuple[int, float]]:
        """(index into passages, score), best first. Zero/negative scores are excluded."""
        if self._bm25 is None:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        return [(i, float(scores[i])) for i in order[:k] if scores[i] > 0]
