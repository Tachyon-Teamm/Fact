"""OWNER: B. Public interface: read a bill photo or PDF into line items. Replace the stub body; keep the signature."""

import logging

from backend.bills.textract import analyze_expense, parse_expense
from backend.common.models import BillLineItem, BillMeta, CheckRequest
from backend.ingest.api import load_upload

log = logging.getLogger(__name__)


def parse_bill(req: CheckRequest) -> tuple[BillMeta, list[BillLineItem]]:
    """Textract AnalyzeExpense → redacted BillMeta + line items (ARCHITECTURE §7.2). Never log bill text."""
    if not req.upload_key:
        return BillMeta(), []
    meta, items = parse_expense(analyze_expense(load_upload(req.upload_key)))
    log.info("parse_bill: %d line items", len(items))
    return meta, items
