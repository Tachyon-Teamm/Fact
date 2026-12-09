"""Opt-in live smoke tests against the real services (cost a fraction of a cent).

    FC_LIVE_TESTS=1 .venv/bin/python -m pytest -q tests/verify/test_live.py

They confirm the request/response shapes we can't check offline: Claude on Bedrock (structured output),
Cohere Rerank on Bedrock, Exa search and Google Fact Check. Skipped by default and in everyone's pre-push run.
"""

import os

import pytest

LIVE = os.environ.get("FC_LIVE_TESTS") == "1"
pytestmark = pytest.mark.skipif(not LIVE, reason="set FC_LIVE_TESTS=1 to call the real services")


@pytest.fixture(autouse=True)
def _offline():
    """Same name as conftest's fixture, so it replaces it here: live tests need the real keys."""
    yield


def test_live_claude_structured_output():
    from backend.verify.llm import CostMeter, call_json
    meter = CostMeter()
    out = call_json("Return the capital of the country named in the input.", "<input>France</input>",
                    {"type": "object", "properties": {"capital": {"type": "string"}}, "required": ["capital"],
                     "additionalProperties": False}, meter=meter, max_tokens=200)
    assert out["capital"].lower() == "paris" and meter.llm_calls == 1


def test_live_cohere_rerank_shape():
    from backend.verify.rerank import cohere_scores
    scores = cohere_scores("RBI was established in 1935",
                           ["The Reserve Bank of India was established on April 1, 1935.", "Cats sleep a lot."])
    assert len(scores) == 2 and scores[0] > scores[1]


@pytest.mark.skipif(not os.environ.get("EXA_API_KEY"), reason="EXA_API_KEY not set")
def test_live_exa_search(tmp_path, monkeypatch):
    from backend.verify import web
    monkeypatch.setattr(web, "LOCAL_EVIDENCE", tmp_path / "e")
    passages, _ = web.search_web(["PIB fact check fake scheme women"])
    assert passages and all(p.tier in ("T1", "T1b") for p in passages)


@pytest.mark.skipif(not os.environ.get("GOOGLE_FACTCHECK_API_KEY"), reason="GOOGLE_FACTCHECK_API_KEY not set")
def test_live_factcheck():
    from backend.verify.factcheck import search_factchecks
    assert isinstance(search_factchecks("5G spreads COVID-19"), list)
