import hashlib
import re
from datetime import datetime, timezone

import numpy as np
import pytest

from backend.common.models import Passage
from backend.search.index import _STOP, Index, rrf, tokens_for_floor

DIM = 4096  # large: avoids hash collisions that a real embedder would not have


def fake_embed(texts):
    """Offline bag-of-words hashing embedder (unit vectors)."""
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    for r, t in enumerate(texts):
        for w in re.findall(r"[a-z0-9]+", t.lower()):
            if w in _STOP:  # content-word model: function words carry no signal
                continue
            out[r, int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1
    n = np.linalg.norm(out, axis=1, keepdims=True)
    n[n == 0] = 1
    return out / n


def mk(i, text):
    return Passage(passage_id=f"p{i}", url=f"https://www.who.int/{i}", domain="who.int", title="T",
                   publisher="WHO", tier="T1", fetched_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                   text=text, origin="corpus")


TEXTS = [
    "malaria symptoms include fever chills and headache after a mosquito bite",
    "the reserve bank warns customers about fraud alert phishing calls and fake links",
    "the government scheme gives free ration to eligible women under the ministry rules",
    "vaccines are tested for safety by the health ministry and regulators every year",
    "cooking oil prices and ceiling price list notified for essential medicines",
] + [f"filler document number {i} about roads rivers and weather patterns" for i in range(20)]


@pytest.fixture
def idx():
    ps = [mk(i, t) for i, t in enumerate(TEXTS)]
    return Index(ps, fake_embed(TEXTS), fake_embed)


@pytest.fixture
def bm25_only():
    return Index([mk(i, t) for i, t in enumerate(TEXTS)], None, None)


def test_rrf_basic():
    r = rrf([[1, 2, 3], [3, 1]])
    assert r[0][0] == 1
    assert r[1][0] == 3
    assert r[0][1] == pytest.approx(1 / 61 + 1 / 62)


def test_search_k_and_sorted(idx):
    res = idx.search("malaria fever symptoms", 3)
    assert 1 <= len(res) <= 3
    assert [p.score for p in res] == sorted((p.score for p in res), reverse=True)
    assert res[0].passage_id == "p0"


@pytest.mark.parametrize("q", ["xyzzy qwerty", "the xyzzy qwerty", "women xyzzy qwerty", "the of and"])
def test_nonsense_returns_nothing(idx, bm25_only, q):
    for ix in (idx, bm25_only):
        assert all(p.score < 0.02 for p in ix.search(q, 5))
        assert ix.search(q, 5) == []


def test_real_query_first(bm25_only):
    assert bm25_only.search("fraud alert reserve bank", 5)[0].passage_id == "p1"


def test_fallback_when_embed_raises():
    def boom(_):
        raise RuntimeError("no creds")
    ix = Index([mk(i, t) for i, t in enumerate(TEXTS)], fake_embed(TEXTS), boom)
    assert ix.search("malaria symptoms", 3)[0].passage_id == "p0"


def test_fallback_scores_same_scale(idx, bm25_only):
    assert bm25_only.search("malaria symptoms", 1)[0].score == pytest.approx(1 / 61)
    assert idx.search("malaria symptoms", 1)[0].score == pytest.approx(2 / 61)


def test_floor_tokens_drop_stopwords():
    assert tokens_for_floor("The xyzzy of qwerty") == {"xyzzy", "qwerty"}


def test_passages_not_mutated(idx):
    idx.search("malaria", 2)
    assert idx.passages[0].score == 0.0
