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


def test_signed_amounts_and_percent():
    from backend.bills.textract import parse_amount
    assert parse_amount("-45.00") == -45.0
    assert parse_amount("(45.00)") == -45.0
    assert parse_amount("- 10") == -10.0
    assert parse_amount("45.00 CR") == -45.0
    assert parse_amount("12.5%") is None
    assert parse_amount("Rs. 1,234.50") == 1234.5


def _resp(items, summary=()):
    return {"ExpenseDocuments": [{"SummaryFields": list(summary), "LineItemGroups": [{"LineItems": [
        {"LineItemExpenseFields": [{"Type": {"Text": "ITEM"}, "ValueDetection": {"Text": n}},
                                   {"Type": {"Text": "PRICE"}, "ValueDetection": {"Text": p}}]}
        for n, p in items]}]}]}


def test_negative_and_zero_lines_skipped():
    _, items = parse_expense(_resp([("Discount offer", "-10.00"), ("Free sample", "0"),
                                    ("Crocin tab", "(5)"), ("Dolo tab", "30")]))
    assert [i.name_raw for i in items] == ["Dolo tab"]


def test_label_based_redaction_without_summary():
    from backend.bills.redact import redact_text
    for s in ["Pt. Name: Ravi Kumar", "Patient: Ravi Kumar", "prescribed by: dr. anil rao",
              "dr anil rao", "Ref. by - Suma Rao"]:
        out = redact_text(s)
        assert not any(w in out.lower() for w in ["ravi", "kumar", "anil", "rao", "suma"]), out
    _, items = parse_expense(_resp([("Dolo 650 Pt. Name: Ravi Kumar", "30")]))
    assert "Ravi" not in items[0].name_raw and "Dolo 650" in items[0].name_raw


def test_landline_redacted_and_pharmacy_kept():
    from backend.bills.redact import redact_text
    for s in ["011-2345 6789", "0124 4567890", "040-23456789"]:
        assert not any(c.isdigit() for c in redact_text("Call " + s))
    meta, _ = parse_expense(_resp([], [{"Type": {"Text": "VENDOR_NAME"},
                                        "ValueDetection": {"Text": "Sai Med 98765 43210"}}]))
    assert meta.pharmacy_name == "Sai Med"


def test_receiver_address_ignored_vendor_address_used():
    def f(t, v):
        return {"Type": {"Text": t}, "LabelDetection": {"Text": ""}, "ValueDetection": {"Text": v}}
    r = _resp([("Crocin", "45.00")], [
        f("RECEIVER_ADDRESS", "12 MG Road, Pune, Maharashtra 411001"),
        f("VENDOR_ADDRESS", "5 Park St, Kolkata, West Bengal 700016"),
    ])
    meta, items = parse_expense(r)
    blob = json.dumps([meta.model_dump(), [i.model_dump() for i in items]])
    assert meta.pincode == "700016" and meta.city == "Kolkata"
    assert "Pune" not in blob and "411001" not in blob and "Maharashtra" not in blob
