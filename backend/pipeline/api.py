"""OWNER: C. Public interface: the whole check, from request to result. Replace the stub body; keep the signature."""

from collections.abc import Callable

from backend.common.models import CheckRequest, CheckResult, Step
from backend.common.samples import sample_result


def run_check(req: CheckRequest, report: Callable[[Step], None]) -> CheckResult:
    """Calls B's read_input / search_corpus / parse_bill, then claims → search → rerank → stance → score.

    Call `report(Step(...))` at each stage, so the UI shows live progress. Never raises for one bad claim:
    that claim becomes CANNOT_VERIFY.
    """
    for name, detail in [("reading", "Reading your input"), ("searching", "Searching official sources"),
                         ("scoring", "Deciding the verdict")]:
        report(Step(name=name, detail=detail, done=True))
    return sample_result()  # STUB
