import json
from pathlib import Path

from backend.bills import api as bills_api
from backend.bills.textract import is_bill_response, parse_expense
from backend.common.models import CheckRequest

SAMPLE = json.loads((Path(__file__).parent / "analyze_expense_sample.json").read_text())
PII = ["Ravi", "Testname", "98765", "43210", "patient@example.com", "example.com", "Test Doctor"]


def test_three_lines_with_amounts():
    meta, items = parse_expense(SAMPLE)
    assert [i.amount for i in items] == [90.0, 1120.5, 28.0]
    assert [i.line_no for i in items] == [1, 2, 3]
    assert items[0].qty == 2 and items[0].unit_price == 45.0 and items[0].mrp == 47.0
    assert meta.pharmacy_name == "Sample Test Pharmacy"
    assert meta.gstin == "27ABCDE1234F1Z5"
    assert meta.pincode == "411001" and meta.bill_date == "12/03/2025"
    assert meta.city == "Pune" and meta.state == "Maharashtra"


def test_pii_absent_from_output():
    meta, items = parse_expense(SAMPLE)
    blob = json.dumps([meta.model_dump(), [i.model_dump() for i in items]])
    for s in PII:
        assert s not in blob


def test_no_line_items_returns_empty():
    resp = {"ExpenseDocuments": [{"SummaryFields": [
        {"Type": {"Text": "VENDOR_NAME"}, "ValueDetection": {"Text": "X Pharmacy"}}]}]}
    meta, items = parse_expense(resp)
    assert items == [] and meta.pharmacy_name == "X Pharmacy"
    assert not is_bill_response(resp)
    assert not is_bill_response({})
    assert is_bill_response(SAMPLE)


def test_parse_bill_uses_seams(monkeypatch):
    monkeypatch.setattr(bills_api, "load_upload", lambda k: b"x")
    monkeypatch.setattr(bills_api, "analyze_expense", lambda b: SAMPLE)
    meta, items = bills_api.parse_bill(CheckRequest(client_id="c", upload_key="k.jpg"))
    assert len(items) == 3


def test_parse_bill_without_upload_is_empty():
    meta, items = bills_api.parse_bill(CheckRequest(client_id="c", text="hi"))
    assert items == []


def test_redact_helpers():
    from backend.bills.redact import redact_text
    out = redact_text("Call 098765-43210 or a@b.in, Dr. Anil Rao says hi")
    assert "43210" not in out and "a@b.in" not in out and "Anil" not in out
