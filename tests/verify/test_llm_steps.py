import pytest

from backend.common.models import Claim, InputText, Segment
from backend.verify.claims import checkworthiness, extract_claims, find_claims, make_queries, top_sentences
from backend.verify.llm import CostMeter, LLMError, call_json, model_id
from backend.verify.stance import label_stance

from .fakes import FakeLLM, passage

FORWARD = "Forwarded: Government is giving Rs 5000 to every woman. Register at this link today!"
CLAIM = Claim(claim_id="c1", text="The Government of India gives Rs 5000 to every woman.",
              span="Government is giving Rs 5000 to every woman", claim_type="scheme",
              entities=["Government of India"])


def inp(text: str) -> InputText:
    return InputText(kind="text", segments=[Segment(seg_id="s1", text=text)])


def claim_item(span, claim="The Government of India gives Rs 5000 to every woman.", checkable=True):
    return {"claim": claim, "span": span, "claim_type": "scheme", "entities": ["Government of India"],
            "checkable": checkable, "queries": ["PIB fact check Rs 5000 women", "Rs 5000 women scheme"]}


# ---------- llm.call_json ----------
def test_call_json_sends_schema_and_counts_cost():
    llm, meter = FakeLLM({"ok": 1}), CostMeter()
    assert call_json("sys", "user", {"type": "object"}, client=llm, meter=meter) == {"ok": 1}
    kw = llm.calls[0]
    assert kw["output_config"]["format"]["type"] == "json_schema" and "temperature" not in kw
    assert kw["model"] == model_id() == "anthropic.claude-haiku-5-5"
    assert meter.as_dict()["llm_calls"] == 1 and meter.as_dict()["input_tokens"] == 100


def test_invalid_json_retries_once_then_errors():  # Review Focus 3
    llm = FakeLLM("not json", "{broken")
    with pytest.raises(LLMError):
        call_json("sys", "user", {}, client=llm)
    assert len(llm.calls) == 2


def test_timeout_then_success_recovers():
    llm = FakeLLM(TimeoutError("slow"), {"ok": True})
    assert call_json("sys", "user", {}, client=llm) == {"ok": True}


def test_model_env_override(monkeypatch):
    monkeypatch.setenv("FC_LLM_MODEL", "anthropic.other")
    assert model_id() == "anthropic.other"


# ---------- claims ----------
def test_claims_keep_verified_span_and_drop_invented_span():
    llm = FakeLLM({"claims": [
        claim_item("Government is giving Rs 5000 to every woman"),
        claim_item("The PM said every man gets a free phone", claim="Every man gets a free phone."),
    ]})
    found = find_claims(inp(FORWARD), client=llm)
    assert [f.claim.span for f in found] == ["Government is giving Rs 5000 to every woman"]
    assert found[0].claim.claim_id == "c1" and found[0].llm_queries
    assert "<input>" in llm.calls[0]["messages"][0]["content"]


def test_opinions_are_dropped():
    llm = FakeLLM({"claims": [claim_item("Register at this link today", claim="Register today.", checkable=False)]})
    assert extract_claims(inp(FORWARD), client=llm) == []


def test_max_claims_cap_and_dedupe():
    text = " ".join(f"Scheme number {i} gives Rs {i}000 to every farmer in India." for i in range(8))
    items = [claim_item(f"Scheme number {i} gives Rs {i}000 to every farmer", claim=f"Scheme {i} pays Rs {i}000.")
             for i in range(8)]
    items.insert(1, items[0])
    assert len(extract_claims(inp(text), client=FakeLLM({"claims": items}))) == 5


def test_short_question_is_one_claim_without_llm():
    llm = FakeLLM()
    [c] = extract_claims(inp("Is it true that drinking hot water cures covid?"), client=llm)
    assert c.text == "Drinking hot water cures covid" and c.claim_type == "health" and llm.calls == []
    assert c.span == "Is it true that drinking hot water cures covid?"


def test_claim_maps_to_segment_timestamp():
    yt = InputText(kind="youtube", segments=[Segment(seg_id="a", text="Hello and welcome everyone.", start_s=0),
                                              Segment(seg_id="b", text=FORWARD, start_s=42.5)])
    [c] = extract_claims(yt, client=FakeLLM({"claims": [claim_item("Government is giving Rs 5000 to every woman")]}))
    assert c.start_s == 42.5


def test_long_input_is_cut_to_20_checkworthy_sentences():
    filler = [f"Hello friend number {i}." for i in range(30)]
    facts = [f"The RBI raised the repo rate to {i}.5 percent in 2024." for i in range(3)]
    kept = top_sentences(" ".join(filler[:15] + facts + filler[15:]), 20)
    assert len(kept) == 20 and all(f in kept for f in facts)
    assert checkworthiness(facts[0]) > checkworthiness(filler[0])


def test_make_queries_templates_plus_llm_and_cap():
    qs = make_queries(CLAIM, ["PIB fact check Rs 5000 women", "Rs 5000 women scheme"])
    assert 2 <= len(qs) <= 4 and "PIB fact check Rs 5000 women" in qs
    assert len({q.lower() for q in qs}) == len(qs)
    assert make_queries(CLAIM)  # templates alone still work when the LLM gave nothing


# ---------- stance ----------
def test_stance_with_verified_quote_uses_source_wording():
    p = passage(text="PIB: This claim is “fake”. No such scheme has been announced by the Government of India.")
    llm = FakeLLM({"labels": [{"n": 1, "stance": "REFUTES", "confidence": "high",
                               "quote": 'This claim is "fake".'}]})
    [s] = label_stance(CLAIM, [p], client=llm)
    assert s.stance == "REFUTES" and s.quote_verified and s.quote == "This claim is “fake”."


def test_stance_quote_not_in_passage_becomes_nei():
    llm = FakeLLM({"labels": [{"n": 1, "stance": "REFUTES", "confidence": "high",
                               "quote": "The government has never launched any scheme for women."}]})
    [s] = label_stance(CLAIM, [passage()], client=llm)
    assert s.stance == "NOT_ENOUGH_INFO" and not s.quote_verified


def test_stance_missing_label_is_nei_and_order_kept():
    ps = [passage("a"), passage("b", text="Unrelated text about roads and bridges in Kerala.")]
    llm = FakeLLM({"labels": [{"n": 2, "stance": "NOT_ENOUGH_INFO", "confidence": "low", "quote": ""}]})
    out = label_stance(CLAIM, ps, client=llm)
    assert [s.passage_id for s in out] == ["a", "b"] and all(s.stance == "NOT_ENOUGH_INFO" for s in out)


def test_stance_grounding_downgrades_ungrounded_support():
    llm = FakeLLM({"labels": [{"n": 1, "stance": "SUPPORTS", "confidence": "high",
                               "quote": "No such scheme has been announced"}]})
    [s] = label_stance(CLAIM, [passage()], client=llm, grounding=lambda c, t: 0.3)
    assert s.stance == "NOT_ENOUGH_INFO" and s.grounding == 0.3 and s.quote_verified


def test_stance_llm_failure_raises_llmerror():
    with pytest.raises(LLMError):
        label_stance(CLAIM, [passage()], client=FakeLLM("x", "y"))


def test_no_passages_no_call():
    llm = FakeLLM()
    assert label_stance(CLAIM, [], client=llm) == [] and llm.calls == []


def test_gemini_client_maps_request_and_response(monkeypatch):
    import json as _json

    import httpx

    from backend.verify.llm import GeminiClient, call_json

    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["key"] = req.headers["x-goog-api-key"]
        seen["body"] = _json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]},
                                                         "finishReason": "STOP"}],
                                         "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3}})

    client = GeminiClient("k", http=httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setenv("FC_LLM_MODEL", "gemini-2.5-flash")
    assert call_json("sys", "user", {"type": "object"}, client=client) == {"ok": 1}
    assert "gemini-2.5-flash:generateContent" in seen["url"] and seen["key"] == "k"
    assert seen["body"]["generationConfig"]["responseJsonSchema"] == {"type": "object"}
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "sys"
