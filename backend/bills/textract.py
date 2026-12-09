"""Textract AnalyzeExpense: call (lazy boto3) and pure parsing into BillMeta + line items."""

import os
import re

from backend.bills.redact import MASK, is_personal_field, redact_text
from backend.common.models import BillLineItem, BillMeta

GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
PIN_RE = re.compile(r"(?<!\d)\d{6}(?!\d)")
STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat",
          "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh",
          "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab",
          "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh",
          "Uttarakhand", "West Bengal", "Delhi", "Jammu and Kashmir", "Ladakh", "Chandigarh",
          "Puducherry"]


def analyze_expense(document_bytes: bytes) -> dict:
    """Real Textract call. Client is created lazily, never at import."""
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "textract", region_name=os.environ.get("AWS_REGION", "us-east-1"),
        config=Config(retries={"max_attempts": 5, "mode": "adaptive"},
                      connect_timeout=5, read_timeout=20))
    return client.analyze_expense(Document={"Bytes": document_bytes})


def _text(node: dict | None) -> str:
    return ((node or {}).get("Text") or "").strip()


def parse_amount(s: str | None) -> float | None:
    if not s:
        return None
    if "%" in s:
        return None
    t = re.sub(r"(?i)₹|\binr\b|\brs\b\.?|/-", "", s).replace(",", "").strip()
    m = re.search(r"\d+(?:\.\d+)?", t)
    if not m:
        return None
    neg = bool(re.match(r"^[-−–]", t) or re.match(r"^\(.*\)$", t) or re.search(r"(?i)\bcr\b\.?$", t))
    return -float(m.group()) if neg else float(m.group())


def _docs(response: dict) -> list[dict]:
    return (response or {}).get("ExpenseDocuments") or []


def is_bill_response(response: dict) -> bool:
    """True when the response holds at least one line item (else callers use the text path)."""
    return any(g.get("LineItems") for d in _docs(response) for g in d.get("LineItemGroups") or [])


def _summary(docs: list[dict]) -> tuple[BillMeta, set[str]]:
    fields = [(_text(f.get("Type")).upper(), _text(f.get("LabelDetection")), _text(f.get("ValueDetection")))
              for d in docs for f in d.get("SummaryFields") or []]
    names = {v for t, l, v in fields if v and is_personal_field(t, l)}
    meta: dict = {}
    for t, l, v in fields:
        if not v or v in names:
            continue
        if t == "VENDOR_NAME" and "pharmacy_name" not in meta:
            meta["pharmacy_name"] = v
        elif t == "INVOICE_RECEIPT_DATE" and "bill_date" not in meta:
            meta["bill_date"] = v
        elif t in ("VENDOR_ADDRESS", "ADDRESS") and "pincode" not in meta:
            pin = PIN_RE.search(v)
            if pin:
                meta["pincode"] = pin.group()
            for st in STATES:
                if re.search(rf"\b{st}\b", v, re.I):
                    meta["state"] = st
                    parts = [p.strip() for p in re.split(r"[,\n]", v)]
                    for i, p in enumerate(parts):
                        if st.lower() in p.lower() and i > 0:
                            meta["city"] = re.sub(r"\d", "", parts[i - 1]).strip() or None
                    if "city" not in meta:
                        before = re.split(re.escape(st), v, flags=re.I)[0]
                        c = re.sub(r"[\d,]+", " ", before.split(",")[-1] if "," in before else "").strip()
                        if c:
                            meta["city"] = c
                    break
    g = GSTIN_RE.search(" ".join(v for _, _, v in fields))
    if g:
        meta["gstin"] = g.group()
    clean = {k: redact_text(v, names) for k, v in meta.items() if v}
    clean = {k: re.sub(r"\s+", " ", v.replace(MASK, "")).strip(" -,;:") for k, v in clean.items()}
    return BillMeta(**{k: v for k, v in clean.items() if v}), names


def parse_expense(response: dict) -> tuple[BillMeta, list[BillLineItem]]:
    """Pure: AnalyzeExpense response -> (BillMeta, line items). All strings are redacted."""
    docs = _docs(response)
    meta, names = _summary(docs)
    items: list[BillLineItem] = []
    for d in docs:
        for grp in d.get("LineItemGroups") or []:
            for li in grp.get("LineItems") or []:
                f: dict[str, str] = {}
                for e in li.get("LineItemExpenseFields") or []:
                    t = _text(e.get("Type")).upper()
                    v = _text(e.get("ValueDetection"))
                    if t == "OTHER" and re.search(r"\bmrp\b", _text(e.get("LabelDetection")), re.I):
                        t = "MRP"
                    f.setdefault(t, v)
                amount = parse_amount(f.get("PRICE"))
                name = redact_text(f.get("ITEM", ""), names)
                if amount is None or amount <= 0 or not re.search(r"[A-Za-z]{2}", name.replace(MASK, "")):
                    continue
                items.append(BillLineItem(
                    line_no=len(items) + 1, name_raw=name, qty=parse_amount(f.get("QUANTITY")),
                    amount=amount, unit_price=parse_amount(f.get("UNIT_PRICE")),
                    mrp=parse_amount(f.get("MRP"))))
    return meta, items
