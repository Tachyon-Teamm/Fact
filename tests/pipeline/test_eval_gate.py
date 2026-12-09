"""The eval runner's maths and gate, offline (the live run needs AWS + keys)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("eval_run", ROOT / "eval" / "run.py")
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)


def row(expected, got, verified=True):
    return {"id": "x", "expected": expected, "got": got, "seconds": 2.0, "verified_quote": verified,
            "llm_calls": 2, "est_usd": 0.001}


def test_claims_file_matches_engine_spec():
    items = ev.load_claims()
    groups = [i["group"] for i in items]
    assert len(items) == 20 and len({i["id"] for i in items}) == 20
    assert groups.count("pib_forward") == 8 and groups.count("who_myth") == 5
    assert groups.count("true_fact") == 4 and groups.count("opinion") == 3
    assert all(i["expected"] in ev.LABELS for i in items)


def test_summary_and_false_true_gate():
    s = ev.summarize([row("FALSE", "FALSE"), row("FALSE", "TRUE"), row("TRUE", "CANNOT_VERIFY", False),
                      row("CANNOT_VERIFY", "CANNOT_VERIFY", False)])
    assert s["false_true"] == 1 and s["accuracy"] == 0.5 and s["cannot_verify_rate"] == 0.5
    assert s["accuracy_decided"] == 0.5 and s["verified_quote_rate"] == 1.0
    assert s["per_label"]["FALSE"] == {"n": 2, "correct": 1}


def test_report_written(tmp_path):
    rows = [dict(row("FALSE", "FALSE"), reasons=[], citation="https://pib.gov.in/x")]
    ev.write_report(ev.summarize(rows), rows, tmp_path / "r.md")
    assert "TRUE on known-false claims: 0" in (tmp_path / "r.md").read_text()
