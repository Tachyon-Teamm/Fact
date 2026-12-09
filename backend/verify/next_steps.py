"""Next-step codes (ARCHITECTURE §8.8). C picks the code and params; the words come from config/next_steps.json
(A's file) by code. Never LLM text (D-007, D-020)."""

from __future__ import annotations

from backend.common.config import load
from backend.common.models import NextStep

HEALTH_TYPES = frozenset({"health", "scientific"})


class _Keep(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _display(v):
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".") if not v.is_integer() else str(int(v))
    return v


def render(code: str, params: dict | None = None) -> NextStep:
    params = params or {}
    template = load("next_steps").get(code, "")
    text = template.format_map(_Keep({k: _display(v) for k, v in params.items()})) if template else ""
    return NextStep(code=code, params=params, text=text)


def for_claim(label: str, claim_type: str, official_url: str | None = None, searched: list[str] | None = None
              ) -> NextStep:
    if label == "CANNOT_VERIFY":
        return render("CANNOT_VERIFY_TIPS", {"searched": searched or []})
    if label in ("FALSE", "MISLEADING") and claim_type in HEALTH_TYPES:
        return render("CONSULT_DOCTOR")
    if label == "FALSE":
        return render("DONT_SHARE_REPORT", {"official_url": official_url} if official_url else {})
    if label == "MISLEADING":
        return render("CHECK_OFFICIAL_PORTAL", {"official_url": official_url} if official_url else {})
    return render("NO_ACTION")


def for_charge(status: str, params: dict) -> NextStep:
    code = {
        "OVER_CEILING": "REFUND_THEN_NPPA",
        "ABOVE_MRP": "REFUND_THEN_LEGAL_METROLOGY",
        "WRONG_GST": "GST_DISPUTE",
        "HIGHER_THAN_TYPICAL": "NO_ACTION",
        "FAIR": "NO_ACTION",
    }.get(status, "CANNOT_VERIFY_TIPS")
    return render(code, params if code != "NO_ACTION" else {})
