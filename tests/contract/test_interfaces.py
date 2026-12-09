"""Contract tests: every public interface keeps its signature and returns valid models.

Run before every push. These must pass with stubs AND with the real implementations.
"""

import inspect

from backend.bills.api import parse_bill
from backend.common.models import (
    BillLineItem, BillMeta, CheckRequest, CheckResult, InputText, Passage, Step,
)
from backend.ingest.api import read_input
from backend.pipeline.api import run_check
from backend.search.api import search_corpus

REQ = CheckRequest(text="Government is giving Rs 5000 to every woman.", client_id="test")


def test_signatures_are_frozen():
    assert list(inspect.signature(read_input).parameters) == ["req"]
    assert list(inspect.signature(search_corpus).parameters) == ["query", "k"]
    assert list(inspect.signature(parse_bill).parameters) == ["req"]
    assert list(inspect.signature(run_check).parameters) == ["req", "report"]


def test_read_input_returns_input_text():
    assert isinstance(read_input(REQ), InputText)


def test_search_corpus_returns_passages_best_first():
    hits = search_corpus("Rs 5000 women scheme", k=5)
    assert len(hits) <= 5 and all(isinstance(p, Passage) for p in hits)
    assert [p.score for p in hits] == sorted((p.score for p in hits), reverse=True)


def test_parse_bill_returns_meta_and_lines():
    meta, lines = parse_bill(REQ)
    assert isinstance(meta, BillMeta) and all(isinstance(x, BillLineItem) for x in lines)


def test_run_check_reports_steps_and_returns_result():
    steps: list[Step] = []
    result = run_check(REQ, steps.append)
    assert isinstance(result, CheckResult) and steps
    for v in result.verdicts:
        assert v.next_step.code and v.trace is not None
        assert v.label == "CANNOT_VERIFY" or v.citations, "every verdict except CANNOT_VERIFY has a citation"
