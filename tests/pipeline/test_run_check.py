"""run_check end to end with every dependency faked (no network, no AWS)."""

from datetime import timedelta

import pytest

from backend.common.models import BillLineItem, BillMeta, CheckRequest, CheckResult, InputText, Segment
from backend.pipeline import api
from backend.pipeline.engine import Deps, run
from tests.verify.fakes import NOW, FakeLLM, passage

REQ = CheckRequest(text="x", client_id="t")
FORWARD = "Forwarded: Government is giving Rs 5000 to every woman. Register at this link today!"
PIB = "PIB Fact Check: This claim is fake. No such scheme has been announced by the Government of India."


@pytest.fixture(autouse=True)
def _no_cache(tmp_path, monkeypatch):
    from backend.verify import web
    monkeypatch.setattr(web, "LOCAL_EVIDENCE", tmp_path / "e")


def claims_reply(*spans):
    return {"claims": [{"claim": f"Claim about: {s}.", "span": s, "claim_type": "scheme",
                        "entities": ["Government of India"], "checkable": True, "queries": ["PIB fact check " + s]}
                       for s in spans]}


def stance_reply(*labels):
    return {"labels": [{"n": i, "stance": st, "confidence": "high", "quote": q} for i, (st, q) in
                       enumerate(labels, 1)]}


def deps(llm, text=FORWARD, corpus=None, web_ps=None, **kw) -> Deps:
    corpus = [passage("pib1", PIB, url="https://pib.gov.in/fc/1", published=NOW - timedelta(days=30))] \
        if corpus is None else corpus
    return Deps(
        read_input=lambda req: InputText(kind="text", segments=[Segment(seg_id="s", text=text)]),
        search_corpus=lambda q, k=30: corpus,
        search_web=lambda qs: (web_ps or [], [{"url": "https://blog.example.com", "reason": "not_allowlisted"}]),
        fetch_pages=lambda urls, qs: ([], []),
        search_factchecks=lambda t: [],
        rerank_score=lambda claim, texts: [0.9] * len(texts),
        llm=llm, now=lambda: NOW, **kw)


def test_false_path_has_citation_trace_and_next_step():
    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"),
                  stance_reply(("REFUTES", "No such scheme has been announced by the Government of India.")))
    steps = []
    res = run(REQ, steps.append, deps(llm))
    [v] = res.verdicts
    assert v.label == "FALSE" and v.next_step.code == "DONT_SHARE_REPORT"
    assert v.citations[0].n == 1 and v.citations[0].deep_link.startswith("https://pib.gov.in/fc/1#:~:text=")
    assert v.citations[0].quote in PIB
    assert v.trace.queries and v.trace.kept[0]["quote_verified"] and v.trace.scores["net"] == -1.0
    assert {"url": "https://blog.example.com", "reason": "not_allowlisted"} in v.trace.rejected
    assert [s.name for s in steps] == ["reading", "finding_claims", "searching", "ranking", "checking_quotes",
                                       "scoring"]
    assert res.cost["llm_calls"] == 2


def test_one_claim_failing_does_not_sink_the_others():
    spans = ("Government is giving Rs 5000 to every woman", "Register at this link today")

    def stance_or_fail(kw):
        if "Register at this link" in kw["messages"][0]["content"]:
            return RuntimeError("boom")  # this claim's stance call fails twice → LLMError
        return stance_reply(("REFUTES", "No such scheme has been announced by the Government of India."))

    llm = FakeLLM(claims_reply(*spans), stance_or_fail, stance_or_fail, stance_or_fail)
    res = run(REQ, lambda s: None, deps(llm))
    by_span = {v.claim.span: v for v in res.verdicts}
    assert by_span[spans[0]].label == "FALSE"
    bad = by_span[spans[1]]
    assert bad.label == "CANNOT_VERIFY" and bad.reason_codes == ["ERROR"]
    assert bad.next_step.code == "CANNOT_VERIFY_TIPS" and bad.trace.queries


def test_paraphrased_quote_gives_cannot_verify_with_trace_reason():
    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"),
                  stance_reply(("REFUTES", "The government never launched any such women scheme.")))
    [v] = run(REQ, lambda s: None, deps(llm)).verdicts
    assert v.label == "CANNOT_VERIFY" and not v.citations
    assert any(r["reason"] == "quote_not_found" for r in v.trace.rejected)


def test_off_allowlist_corpus_passage_is_never_evidence():
    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"), stance_reply())
    blog = passage("b", PIB, url="https://random-blog.com/x")
    [v] = run(REQ, lambda s: None, deps(llm, corpus=[blog])).verdicts
    assert v.label == "CANNOT_VERIFY" and {"url": blog.url, "reason": "not_allowlisted"} in v.trace.rejected


def test_stub_sample_passages_are_never_evidence():
    from backend.common.samples import sample_passages
    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"), stance_reply())
    [v] = run(REQ, lambda s: None, deps(llm, corpus=sample_passages())).verdicts
    assert v.label == "CANNOT_VERIFY" and any(r["reason"] == "sample_data" for r in v.trace.rejected)


def test_claim_extraction_failure_is_one_error_verdict():
    res = run(REQ, lambda s: None, deps(FakeLLM("bad", "bad")))
    [v] = res.verdicts
    assert v.label == "CANNOT_VERIFY" and v.reason_codes == ["ERROR"] and v.claim.span in FORWARD


def test_no_checkable_claim():
    res = run(REQ, lambda s: None, deps(FakeLLM({"claims": []})))
    assert res.verdicts[0].reason_codes == ["NO_CHECKABLE_CLAIM"]


def test_retriever_failure_still_gives_a_result():
    def broken(q, k=30):
        raise ConnectionError("index down")

    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"))
    d = deps(llm)
    d.search_corpus = broken
    [v] = run(REQ, lambda s: None, d).verdicts
    assert v.label == "CANNOT_VERIFY" and any(r["reason"].startswith("search_error") for r in v.trace.rejected)


def test_slow_retriever_hits_deadline_and_is_traced(monkeypatch):
    import time

    from backend.common.config import load
    monkeypatch.setitem(load("engine")["deadlines_s"], "retrieval", 0.2)

    def slow_web(qs):
        time.sleep(1.5)
        return [], []

    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"),
                  stance_reply(("REFUTES", "No such scheme has been announced by the Government of India.")))
    d = deps(llm)
    d.search_web = slow_web
    t0 = time.monotonic()
    [v] = run(REQ, lambda s: None, d).verdicts
    assert time.monotonic() - t0 < 1.0  # did not wait for the straggler
    assert v.label == "FALSE"  # corpus evidence still decides
    assert {"url": "web", "reason": "timeout"} in v.trace.rejected


def test_slow_claim_becomes_timeout_verdict(monkeypatch):
    import time

    from backend.common.config import load
    monkeypatch.setitem(load("engine")["deadlines_s"], "claim", 0.3)

    def slow_corpus(q, k=30):
        time.sleep(1.5)
        return []

    d = deps(FakeLLM(claims_reply("Government is giving Rs 5000 to every woman")))
    d.search_corpus = slow_corpus
    t0 = time.monotonic()
    [v] = run(REQ, lambda s: None, d).verdicts
    assert time.monotonic() - t0 < 1.0
    assert v.label == "CANNOT_VERIFY" and v.reason_codes == ["TIMEOUT"]


def test_unexpected_extraction_error_degrades(monkeypatch):
    import backend.pipeline.engine as eng

    def boom(*a, **k):
        raise KeyError("not an LLMError")

    monkeypatch.setattr(eng, "find_claims", boom)
    [v] = run(REQ, lambda s: None, deps(FakeLLM())).verdicts
    assert v.label == "CANNOT_VERIFY" and v.reason_codes == ["ERROR"]


def test_cost_records_model_and_prompt_versions():
    llm = FakeLLM(claims_reply("Government is giving Rs 5000 to every woman"), stance_reply())
    cost = run(REQ, lambda s: None, deps(llm)).cost
    assert cost["model"] and set(cost["prompts"]) == {"claim_extract", "stance"}


def test_bill_path_uses_price_rules():
    meta = BillMeta(state="MH")
    lines = [BillLineItem(line_no=1, name_raw="Zyxo 10 Tab 10's", amount=10.0)]
    seen = {}

    def check(m, ls, vc):
        seen["args"] = (m, ls, vc)
        from backend.price.rules import check_charges
        return check_charges(m, ls, vc)

    d = deps(FakeLLM())
    d.read_input = lambda req: InputText(kind="bill", segments=[], is_bill=True)
    d.parse_bill = lambda req: (meta, lines)
    d.check_charges = check
    steps = []
    res = run(REQ, steps.append, d)
    assert res.input_kind == "bill" and res.charges[0].user_verdict == "CANNOT_VERIFY"
    assert [s.name for s in steps] == ["reading", "pricing"] and seen["args"][0] is meta


def test_api_stub_switch(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "true")
    res = api.run_check(REQ, lambda s: None)
    assert isinstance(res, CheckResult) and res.verdicts[0].reason_codes == ["SAMPLE_DATA"]
    monkeypatch.setenv("USE_STUBS", "false")
    assert api._use_stubs() is False
    monkeypatch.delenv("USE_STUBS")
    assert api._use_stubs() is True  # under pytest, unset means stubs
