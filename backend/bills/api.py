"""OWNER: B. Public interface: read a bill photo or PDF into line items. Replace the stub body; keep the signature."""

from backend.common.models import BillLineItem, BillMeta, CheckRequest
from backend.common.samples import sample_bill


def parse_bill(req: CheckRequest) -> tuple[BillMeta, list[BillLineItem]]:
    """Textract AnalyzeExpense → redacted BillMeta + line items (ARCHITECTURE §7.2). Never log bill text."""
    return sample_bill()  # STUB
