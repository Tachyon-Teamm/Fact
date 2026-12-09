"""Complaint drafts from config/authorities.json. Never includes patient PII."""

from datetime import date

from backend.common.config import load
from backend.common.models import ChargeFinding, Job

DASH = "—"


def _ref(finding: ChargeFinding):
    for c in finding.checks:
        if c.ref:
            return c.ref
    return None


def build(job: Job, f: ChargeFinding) -> dict:
    cfg = load("authorities")
    entry = cfg.get(f.next_step.code) or cfg["_default"]
    meta = job.result.bill_meta if job.result else None
    ref = _ref(f)

    def s(v) -> str:
        return DASH if v is None or v == "" else str(v)

    values = {
        "name_raw": s(f.name_raw),
        "billed_unit": s(f.billed_unit),
        "overcharge_amount": s(f.overcharge_amount),
        "reference_value": s(ref.value if ref else None),
        "source_url": s(ref.source_url if ref else None),
        "as_of": s(ref.as_of if ref else None),
        "city": s(meta.city if meta else None),
        "state": s(meta.state if meta else None),
        "bill_date": s(meta.bill_date if meta else None),
        "today": date.today().isoformat(),
    }
    return {
        "draft_md": entry["template"].format_map(values),
        "authority": entry["authority"],
        "portal_url": entry["portal_url"],
    }
