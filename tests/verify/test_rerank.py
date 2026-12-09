from backend.verify.rerank import rerank

from .fakes import passage


def by_text(scores: dict):
    return lambda claim, texts: [scores[t] for t in texts]


def test_domain_cap_keeps_at_most_two_per_domain():  # Review Focus 4
    ps = [passage(f"p{i}", text=f"text {i}", url=f"https://pib.gov.in/{i}") for i in range(5)]
    ps.append(passage("w", text="who text", url="https://who.int/a"))
    scores = {f"text {i}": 0.9 - i * 0.01 for i in range(5)} | {"who text": 0.5}
    kept, rejected = rerank("claim", ps, score_fn=by_text(scores))
    assert [p.passage_id for p in kept] == ["p0", "p1", "w"]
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
    ps = [passage(f"p{i}", text=f"t{i}", url=f"https://site{i}.gov.in/x") for i in range(12)]
    kept, rejected = rerank("claim", ps, score_fn=lambda c, t: [0.9] * len(t))
    assert len(kept) == 8 and sum(r["reason"] == "below_top_k" for r in rejected) == 4


def test_reranker_failure_falls_back_to_lexical():
    def broken(claim, texts):
        raise TimeoutError("bedrock down")

    kept, rejected = rerank("government scheme women", [passage("a", text="government scheme for women")],
                            score_fn=broken)
    assert kept and rejected[0]["reason"].startswith("rerank_unavailable")


def test_empty_input():
    assert rerank("claim", [], score_fn=lambda c, t: []) == ([], [])
