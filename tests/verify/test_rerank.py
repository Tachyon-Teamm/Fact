from backend.verify.rerank import rerank

from .fakes import passage


def by_text(scores: dict):
    return lambda claim, texts: [scores[t] for t in texts]


def test_domain_cap_keeps_at_most_cap_per_domain():  # Review Focus 4
    from backend.common.config import load

    cap = load("engine")["max_per_domain"]
    n = cap + 3
    ps = [passage(f"p{i}", text=f"text {i}", url=f"https://pib.gov.in/{i}") for i in range(n)]
    ps.append(passage("w", text="who text", url="https://who.int/a"))
    scores = {f"text {i}": 0.9 - i * 0.01 for i in range(n)} | {"who text": 0.5}
    kept, rejected = rerank("claim", ps, score_fn=by_text(scores))
    assert [p.passage_id for p in kept] == [f"p{i}" for i in range(cap)] + ["w"]
    assert sum(r["reason"] == "domain_cap" for r in rejected) == 3
    assert kept[0].score == 0.9


def test_threshold_drops_low_relevance():
    ps = [passage("a", text="a a"), passage("b", text="b b", url="https://who.int/b")]
    kept, rejected = rerank("claim", ps, score_fn=by_text({"a a": 0.8, "b b": 0.05}))
    assert [p.passage_id for p in kept] == ["a"]
    assert rejected == [{"url": "https://who.int/b", "reason": "low_relevance", "rerank": 0.05}]


def test_duplicates_removed_before_scoring():
    calls = []

    def fn(claim, texts):
        calls.append(len(texts))
        return [0.9] * len(texts)

    kept, rejected = rerank("claim", [passage("a"), passage("a"), passage("b", text="other")], score_fn=fn)
    assert calls == [2] and len(kept) == 2 and rejected[0]["reason"] == "duplicate"


def test_top_k_cap():
    from backend.common.config import load

    k = load("engine")["rerank_keep"]
    ps = [passage(f"p{i}", text=f"t{i}", url=f"https://site{i}.gov.in/x") for i in range(k + 4)]
    kept, rejected = rerank("claim", ps, score_fn=lambda c, t: [0.9] * len(t))
    assert len(kept) == k and sum(r["reason"] == "below_top_k" for r in rejected) == 4


def test_reranker_failure_falls_back_to_lexical():
    def broken(claim, texts):
        raise TimeoutError("bedrock down")

    kept, rejected = rerank("government scheme women", [passage("a", text="government scheme for women")],
                            score_fn=broken)
    assert kept and rejected[0]["reason"].startswith("rerank_unavailable")


def test_parse_cohere_orders_by_index_and_accepts_both_key_spellings():
    import pytest

    from backend.verify.rerank import parse_cohere
    data = {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevanceScore": 0.1}]}
    assert parse_cohere(data, 2) == [0.1, 0.9]
    with pytest.raises(TypeError):
        parse_cohere({"message": "ValidationException"}, 2)
    with pytest.raises(ValueError):
        parse_cohere({"results": [{"index": 5, "relevance_score": 0.5}]}, 2)


def test_empty_input():
    assert rerank("claim", [], score_fn=lambda c, t: []) == ([], [])
