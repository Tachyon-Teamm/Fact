"""Hybrid index over the Official Corpus: BM25 + dense cosine, fused by RRF (ENGINE 4.2)."""
import json
import logging
import re
from pathlib import Path

import numpy as np

from backend.common.models import Passage
from backend.search.bm25 import Bm25, tokenize

log = logging.getLogger(__name__)

CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "corpus"
PASSAGES_PATH = CORPUS_DIR / "passages.jsonl"
VECTORS_PATH = CORPUS_DIR / "vectors.npy"

POOL = 50          # candidates taken from each retriever
RRF_K = 60
# Dense relevance floor: keep a passage only if cosine >= MIN_COS. A (tuned after the real
# build) knob; Titan V2 unrelated text usually sits well below 0.2.
MIN_COS = 0.2
# BM25 relevance floor: a passage must contain at least MIN_TERM_FRAC of the distinct
# non-stopword query terms. Terms absent from the whole corpus (typos, nonsense) still count in
# the denominator, so "the xyzzy qwerty" or "women xyzzy qwerty" match 0/2 or 1/3 and return [].
MIN_TERM_FRAC = 0.4
_STOP = set("""a an the and or but of to in on at by for with from as is are was were be been it its this
that these those i you he she we they my your his her our their me him them do does did not no so if
than then there here what which who whom how why when where about into over under can could will
would should may might has have had""".split())


def tokens_for_floor(query: str) -> set[str]:
    return {t for t in tokenize(query) if t not in _STOP}


def rrf(rankings: list[list[int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: score = sum 1/(k + rank), rank 1-based. Best first."""
    score: dict[int, float] = {}
    for ranking in rankings:
        for r, i in enumerate(ranking, 1):
            score[i] = score.get(i, 0.0) + 1.0 / (k + r)
    return sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))


class Index:
    def __init__(self, passages: list[Passage], vectors: np.ndarray | None = None, embedder=None):
        if vectors is not None and len(vectors) != len(passages):
            raise ValueError(f"vectors rows {len(vectors)} != passages {len(passages)}")
        self.passages = passages
        self.vectors = vectors
        self.embedder = embedder
        self.bm25 = Bm25(passages)
        self._toks = [set(tokenize(p.text)) for p in passages]

    def _bm25_list(self, query: str) -> list[int]:
        terms = tokens_for_floor(query)
        if not terms:
            return []
        need = MIN_TERM_FRAC * len(terms)
        hits = self.bm25.top(query, max(POOL * 4, POOL))
        return [i for i, _ in hits if len(terms & self._toks[i]) >= need][:POOL]

    def _dense_list(self, query: str) -> list[int] | None:
        """None means dense is unavailable (no vectors / embedder failure)."""
        if self.vectors is None or self.embedder is None:
            return None
        try:
            q = np.asarray(self.embedder([query]), dtype=np.float32)[0]
        except Exception as e:  # never raise from search; query text is not logged
            log.warning("query embedding failed (%s); using BM25 only", type(e).__name__)
            return None
        n = np.linalg.norm(q)
        if n == 0:
            return []
        norms = np.linalg.norm(self.vectors, axis=1)
        norms[norms == 0] = 1
        cos = (self.vectors @ q) / (norms * n)
        order = np.argsort(-cos)[:POOL]
        return [int(i) for i in order if cos[i] >= MIN_COS]

    def search(self, query: str, k: int = 30) -> list[Passage]:
        lists = [self._bm25_list(query)]
        dense = self._dense_list(query)
        if dense is not None:
            lists.append(dense)
        return [self.passages[i].model_copy(update={"score": s}) for i, s in rrf(lists)[:k]]


def load_passages(path: Path = PASSAGES_PATH) -> list[Passage]:
    with open(path, encoding="utf-8") as f:
        return [Passage.model_validate_json(line) for line in f if line.strip()]


_default: Index | None = None
_loaded = False


def get_index() -> Index | None:
    """Lazy, once-per-process default index. None if passages.jsonl is missing."""
    global _default, _loaded
    if _loaded:
        return _default
    _loaded = True
    if not PASSAGES_PATH.exists():
        log.warning("passages.jsonl missing; search returns nothing")
        return None
    passages = load_passages()
    vectors, embedder = None, None
    if VECTORS_PATH.exists():
        v = np.load(VECTORS_PATH)
        if len(v) == len(passages):
            vectors = v
            from backend.search.embed import embed
            embedder = embed
        else:
            log.warning("vectors.npy rows != passages; ignoring vectors (BM25 only)")
    else:
        log.warning("vectors.npy not found; BM25 only")
    _default = Index(passages, vectors, embedder)
    return _default


def set_default(index: Index | None) -> None:
    """Test hook: inject (or reset with None) the process-wide index."""
    global _default, _loaded
    _default, _loaded = index, index is not None
