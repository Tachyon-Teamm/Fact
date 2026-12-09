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


# ---- review fixes: get_index, threads, load fallbacks, build, shapes ----
import threading

from backend.search import build as build_mod
from backend.search import index as index_mod


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    pf = tmp_path / "passages.jsonl"
    pf.write_text("\n".join(mk(i, t).model_dump_json() for i, t in enumerate(TEXTS)) + "\n")
    monkeypatch.setattr(index_mod, "PASSAGES_PATH", pf)
    monkeypatch.setattr(index_mod, "VECTORS_PATH", tmp_path / "vectors.npy")
    monkeypatch.setattr(build_mod, "PASSAGES_PATH", pf)
    monkeypatch.setattr(build_mod, "VECTORS_PATH", tmp_path / "vectors.npy")
    index_mod.set_default(None)
    yield tmp_path
    index_mod.set_default(None)


def test_get_index_threads_all_get_same_index(corpus, monkeypatch):
    orig = index_mod.load_passages

    def slow(*a, **k):
        import time
        time.sleep(0.2)
        return orig(*a, **k)
    monkeypatch.setattr(index_mod, "load_passages", slow)
    got = []
    ts = [threading.Thread(target=lambda: got.append(index_mod.get_index())) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(got) == 8 and got[0] is not None and all(g is got[0] for g in got)


def test_bad_passages_raises_then_retries(corpus):
    good = index_mod.PASSAGES_PATH.read_text()
    index_mod.PASSAGES_PATH.write_text("{not json\n")
    with pytest.raises(RuntimeError):
        index_mod.get_index()
    index_mod.PASSAGES_PATH.write_text(good)
    assert index_mod.get_index() is not None  # failure was not cached


@pytest.mark.parametrize("arr", [np.zeros((25, 100), np.float32), np.zeros((3, 512), np.float32), None])
def test_bad_vectors_fall_back_to_bm25(corpus, arr):
    if arr is None:
        (corpus / "vectors.npy").write_bytes(b"garbage")
    else:
        np.save(corpus / "vectors.npy", arr)
    ix = index_mod.get_index()
    assert ix is not None and ix.vectors is None
    assert ix.search("malaria symptoms", 1)[0].passage_id == "p0"


def test_missing_passages_returns_none(corpus):
    index_mod.PASSAGES_PATH.unlink()
    assert index_mod.get_index() is None


def test_negative_k(idx):
    assert idx.search("malaria", -1) == [] and idx.search("malaria", 0) == []


def test_wrong_shape_embedder_falls_back(idx):
    ix = Index(idx.passages, idx.vectors, lambda t: np.zeros((1, 7), np.float32))
    assert ix.search("malaria symptoms", 1)[0].score == pytest.approx(1 / 61)


def test_non_2d_vectors_rejected():
    with pytest.raises(ValueError):
        Index([mk(0, "a b")], np.zeros(5, np.float32), fake_embed)


def test_build_vectors_refuses_mismatch(corpus, monkeypatch):
    np.save(corpus / "vectors.npy", np.zeros((3, 512), np.float32))
    monkeypatch.setattr("backend.search.embed.embed", lambda t: pytest.fail("must not embed"))
    with pytest.raises(SystemExit):
        build_mod.build_vectors()


def test_build_vectors_atomic(corpus, monkeypatch):
    monkeypatch.setattr("backend.search.embed.embed", lambda t: np.ones((len(t), 512), np.float32))
    assert build_mod.build_vectors() == len(TEXTS)
    assert np.load(corpus / "vectors.npy").shape == (len(TEXTS), 512)
    assert not (corpus / "vectors.npy.tmp").exists()

    def boom(t):
        raise RuntimeError("throttled")
    (corpus / "vectors.npy").unlink()
    monkeypatch.setattr("backend.search.embed.embed", boom)
    with pytest.raises(SystemExit):
        build_mod.build_vectors()
    assert not (corpus / "vectors.npy").exists()


# ---- long WhatsApp forwards (real corpus, BM25-only if no vectors) ----
FWD1 = ("Forwarded many times\n🙏🙏 URGENT!! Doctors in Italy have confirmed that adding black pepper to your "
        "soup prevents coronavirus. Please share with all your family and friends, save lives 🙏 जल्दी शेयर करें")
FWD2 = ("Good morning everyone. My cousin who works at a hospital told me that epilepsy is contagious and you "
        "can catch it by touching someone during a seizure. Keep your kids away!! Share this message")


# BM25-only: forward 1 ranks the myth-busters page first; forward 2 only top-3 (generic words outrank
# "epilepsy"; rank 1 needs the dense list).
@pytest.mark.parametrize("q,url,top", [
    (FWD1, "https://www.who.int/emergencies/diseases/novel-coronavirus-2019/advice-for-public/myth-busters", 1),
    (FWD2, "https://www.who.int/news-room/fact-sheets/detail/epilepsy", 3),
])
def test_long_forward_hits_real_corpus(q, url, top):
    index_mod.set_default(None)
    try:
        ix = index_mod.get_index()
        ix.vectors = None  # force BM25-only: deterministic and offline
        res = ix.search(q, 5)
        urls = [r.url for r in res[:top]]
        assert url in urls, urls
    finally:
        index_mod.set_default(None)


def test_mixed_nonsense_still_empty(bm25_only):
    assert bm25_only.search("malaria xyzzy qwerty zork", 5) == []
