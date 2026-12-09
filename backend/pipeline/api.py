"""OWNER: C. Public interface: the whole check, from request to result. Replace the stub body; keep the signature."""

import os
from collections.abc import Callable

from backend.common.models import CheckRequest, CheckResult, Step, StepName
from backend.common.samples import sample_result


def _use_stubs() -> bool:
    """USE_STUBS=true → sample data; USE_STUBS=false → the real engine.
    Unset → the real engine, except under pytest, so everyone's contract tests stay offline, fast and free."""
    v = os.environ.get("USE_STUBS", "").strip().lower()
    if v in ("1", "true", "yes"):
        return True
    if v in ("0", "false", "no"):
        return False
    return "PYTEST_CURRENT_TEST" in os.environ


def run_check(req: CheckRequest, report: Callable[[Step], None]) -> CheckResult:
    """Calls B's read_input / search_corpus / parse_bill, then claims → search → rerank → stance → score.

    Call `report(Step(...))` at each stage, so the UI shows live progress. Never raises for one bad claim:
    that claim becomes CANNOT_VERIFY. Each stage is reported once, with done=True.
    """
    if _use_stubs():
        stub_steps: list[tuple[StepName, str]] = [
            ("reading", "Reading your input"), ("searching", "Searching official sources"),
            ("scoring", "Deciding the verdict")]
        for name, detail in stub_steps:
            report(Step(name=name, detail=detail, done=True))
        return sample_result()

    from backend.pipeline.engine import run  # imported lazily so stub mode never loads AWS clients

    return run(req, report)
