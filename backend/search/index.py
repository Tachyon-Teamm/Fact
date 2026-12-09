"""Hybrid index over the Official Corpus: BM25 + dense cosine, fused by RRF (ENGINE 4.2)."""
import json
import logging
import math
import threading
from pathlib import Path

import numpy as np

from backend.common.models import Passage
from backend.search.bm25 import Bm25, tokenize

log = logging.getLogger(__name__)

CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "corpus"
PASSAGES_PATH = CORPUS_DIR / "passages.jsonl"
VECTORS_PATH = CORPUS_DIR / "vectors.npy"

DENSE_DIM = 512
POOL = 50          # candidates taken from each retriever
RRF_K = 60
# Dense relevance floor: keep a passage only if cosine >= MIN_COS. A (tuned after the real
# build) knob; Titan V2 unrelated text usually sits well below 0.2.
MIN_COS = 0.2
# BM25 relevance floor: a passage must contain at least MIN_TERM_FRAC of the distinct
# non-stopword query terms. Terms absent from the whole corpus (typos, nonsense) still count in
# the denominator, so "the xyzzy qwerty" or "women xyzzy qwerty" match 0/2 or 1/3 and return [].
MIN_TERM_FRAC = 0.4
# ...but never more than MAX_TERMS_NEEDED, so long forwards full of filler/emoji/other-script text still match.
MAX_TERMS_NEEDED = 3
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
        if vectors is not None:
            if vectors.ndim != 2:
                raise ValueError(f"vectors shape {vectors.shape}, expected 2-D")
            norms = np.linalg.norm(vectors, axis=1)
            norms[norms == 0] = 1
            self._norms = norms
        self.bm25 = Bm25(passages)
        self._toks = [set(tokenize(p.text)) for p in passages]

    def _bm25_list(self, query: str) -> list[int]:
        terms = tokens_for_floor(query)
        if not terms:
            return []
        need = min(math.ceil(MIN_TERM_FRAC * len(terms)), MAX_TERMS_NEEDED)
        hits = self.bm25.top(query, max(POOL * 4, POOL))
        return [i for i, _ in hits if len(terms & self._toks[i]) >= need][:POOL]

    def _dense_list(self, query: str) -> list[int] | None:
        """None means dense is unavailable (no vectors / embedder failure)."""
        if self.vectors is None or self.embedder is None:
            return None
        try:
            q = np.asarray(self.embedder([query]), dtype=np.float32)
            if q.shape != (1, self.vectors.shape[1]):
                raise ValueError("bad embedding shape")
            q = q[0]
        except Exception as e:  # never raise from search; query text is not logged
            log.warning("query embedding failed (%s); using BM25 only", type(e).__name__)
            return None
        n = np.linalg.norm(q)
        if n == 0:
            return []
        cos = (self.vectors @ q) / (self._norms * n)
        order = np.argsort(-cos)[:POOL]
        return [int(i) for i in order if cos[i] >= MIN_COS]

    def search(self, query: str, k: int = 30) -> list[Passage]:
        if k <= 0:
            return []
        lists = [self._bm25_list(query)]
        dense = self._dense_list(query)
        if dense is not None:
            lists.append(dense)
        return [self.passages[i].model_copy(update={"score": s}) for i, s in rrf(lists)[:k]]


def load_passages(path: Path | None = None) -> list[Passage]:
    path = path or PASSAGES_PATH
    with open(path, encoding="utf-8") as f:
        return [Passage.model_validate_json(line) for line in f if line.strip()]


_default: Index | None = None
_loaded = False
_lock = threading.Lock()


def get_index() -> Index | None:
    """Lazy, once-per-process, thread-safe default index.

    None if passages.jsonl is missing (cached). A bad passages.jsonl raises on this call and is
    retried on the next. A bad vectors.npy (unreadable, wrong rows or width) falls back to BM25 only.
    """
    global _default, _loaded
    if _loaded:
        return _default
    with _lock:
        if _loaded:
            return _default
        if not PASSAGES_PATH.exists():
            log.warning("passages.jsonl missing; search returns nothing")
            _default, _loaded = None, True
            return None
        try:
            passages = load_passages()
        except Exception as e:
            raise RuntimeError(f"cannot load {PASSAGES_PATH.name}: {type(e).__name__}: {e}") from e
        vectors, embedder = None, None
        if VECTORS_PATH.exists():
            try:
                v = np.load(VECTORS_PATH)
                if v.ndim != 2 or v.shape != (len(passages), DENSE_DIM):
                    raise ValueError(f"shape {v.shape}")
                vectors = v.astype(np.float32, copy=False)
                from backend.search.embed import embed
                embedder = embed
            except Exception as e:
                log.warning("vectors.npy unusable (%s); BM25 only", type(e).__name__)
                vectors = None
        else:
            log.warning("vectors.npy not found; BM25 only")
        _default = Index(passages, vectors, embedder)
        _loaded = True  # last, so other threads never see a half-built state
        return _default


def set_default(index: Index | None) -> None:
    """Test hook: inject (or reset with None) the process-wide index."""
    global _default, _loaded
    with _lock:
        _default, _loaded = index, index is not None
