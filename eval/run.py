"""Eval gate (ENGINE §10). Run after every prompt or threshold change:

    USE_STUBS=false python eval/run.py            # all claims, writes eval/report.md
    USE_STUBS=false python eval/run.py --limit 5  # quick smoke run

Prints accuracy, the CANNOT_VERIFY rate, the number of TRUE verdicts given to known-false claims (MUST be 0),
the share of decided verdicts that carry a verified official quote (target 100%), latency and cost.
Exit code 1 if the gate fails (any false TRUE), so it can run in CI.

Each claim is fed to the engine as plain text (B's reader is bypassed so the eval only measures C). B's corpus
is used when it is real; its stub's sample passages are filtered out by the engine.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.common.models import CheckRequest, InputText, Segment  # noqa: E402

CLAIMS = Path(__file__).with_name("claims.jsonl")
REPORT = Path(__file__).with_name("report.md")
LABELS = ("TRUE", "FALSE", "MISLEADING", "CANNOT_VERIFY")


def load_claims(path: Path = CLAIMS) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def summarize(rows: list[dict]) -> dict:
    """rows: {id, expected, got, seconds, verified_quote, llm_calls, est_usd}."""
    n = len(rows)
    correct = sum(r["got"] == r["expected"] for r in rows)
    decided = [r for r in rows if r["got"] != "CANNOT_VERIFY"]
    per_label = {}
    for lab in LABELS:
        sub = [r for r in rows if r["expected"] == lab]
        if sub:
            per_label[lab] = {"n": len(sub), "correct": sum(r["got"] == lab for r in sub)}
    return {
        "n": n,
        "accuracy": round(correct / n, 3) if n else 0.0,
        "accuracy_decided": round(sum(r["got"] == r["expected"] for r in decided) / len(decided), 3)
        if decided else None,
        "cannot_verify_rate": round(sum(r["got"] == "CANNOT_VERIFY" for r in rows) / n, 3) if n else 0.0,
        "false_true": sum(r["expected"] == "FALSE" and r["got"] == "TRUE" for r in rows),
        "verified_quote_rate": round(sum(r["verified_quote"] for r in decided) / len(decided), 3)
        if decided else None,
        "avg_seconds": round(sum(r["seconds"] for r in rows) / n, 2) if n else 0.0,
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "est_usd": round(sum(r["est_usd"] for r in rows), 4),
        "per_label": per_label,
    }


def run_one(item: dict) -> dict:
    from backend.pipeline.engine import Deps, run

    deps = Deps(read_input=lambda req: InputText(kind="text", segments=[Segment(seg_id="s1", text=req.text)]))
    t0 = time.monotonic()
    try:
        res = run(CheckRequest(text=item["text"], client_id="eval"), lambda s: None, deps)
        v = res.verdicts[0] if res.verdicts else None
        got = v.label if v else "CANNOT_VERIFY"
        verified = bool(v and any(c.tier in ("T1", "T1b") for c in v.citations))
        cost = res.cost
        reasons = v.reason_codes if v else ["NO_VERDICT"]
        cite = v.citations[0].url if v and v.citations else ""
    except Exception as e:  # noqa: BLE001 — the report should still be written
        got, verified, cost, reasons, cite = "CANNOT_VERIFY", False, {}, [f"CRASH:{type(e).__name__}"], ""
    return {"id": item["id"], "group": item["group"], "expected": item["expected"], "got": got,
            "seconds": round(time.monotonic() - t0, 2), "verified_quote": verified, "reasons": reasons,
            "citation": cite, "llm_calls": cost.get("llm_calls", 0), "est_usd": cost.get("est_usd", 0.0)}


def write_report(summary: dict, rows: list[dict], path: Path = REPORT) -> None:
    lines = [
        "# Eval report", "",
        f"- Claims: {summary['n']}",
        f"- Accuracy (all): {summary['accuracy']:.0%}",
        f"- Accuracy (decided only): {summary['accuracy_decided']}",
        f"- CANNOT_VERIFY rate: {summary['cannot_verify_rate']:.0%}",
        f"- **TRUE on known-false claims: {summary['false_true']} (must be 0)**",
        f"- Decided verdicts with a verified official quote: {summary['verified_quote_rate']}",
        f"- Average seconds per claim: {summary['avg_seconds']}",
        f"- LLM calls: {summary['llm_calls']} · est. cost ${summary['est_usd']}",
        "", "| id | expected | got | s | reasons | first citation |", "|---|---|---|---|---|---|",
    ]
    for r in rows:
        mark = "" if r["got"] == r["expected"] else " ✗"
        lines.append(f"| {r['id']} | {r['expected']} | {r['got']}{mark} | {r['seconds']} | "
                     f"{', '.join(r['reasons'])} | {r['citation']} |")
    path.write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="comma-separated ids or groups")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args(argv)

    items = load_claims()
    if args.only:
        keep = set(args.only.split(","))
        items = [i for i in items if i["id"] in keep or i["group"] in keep]
    if args.limit:
        items = items[: args.limit]

    rows = []
    for item in items:
        r = run_one(item)
        rows.append(r)
        flag = "ok " if r["got"] == r["expected"] else "XX "
        print(f"{flag}{r['id']:<8} expected {r['expected']:<13} got {r['got']:<13} {r['seconds']:>6}s "
              f"{','.join(r['reasons'])}", flush=True)

    s = summarize(rows)
    print(json.dumps({k: v for k, v in s.items() if k != "per_label"}, indent=2))
    if not args.no_report:
        write_report(s, rows)
        print(f"report: {REPORT}")
    if s["false_true"]:
        print("GATE FAILED: a known-false claim was rated TRUE", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
