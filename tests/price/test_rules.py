"""Bill rules against a temporary, made-up reference set (test values only, not real prices)."""

import json

import pytest

from backend.common.models import BillLineItem, BillMeta
from backend.price import rules
from backend.price.match import Reference, match_line, parse_line
from backend.price.rules import check_charges, detect_region

URL = "https://nppa.gov.in/test-notification"


@pytest.fixture
def ref(tmp_path) -> Reference:
    files = {
        "nppa_ceiling.json": [
            {"key": "paracetamol|650mg|tablet", "generic": "paracetamol", "strength": "650mg", "form": "tablet",
             "ceiling_per_unit": 2.0, "includes_gst": False, "source_url": URL, "as_of": "2026-04-01",
             "quote": "TEST LINE"},
            {"key": "amoxicillin|500mg|capsule", "ceiling_per_unit": 5.0, "includes_gst": False,
             "source_url": URL, "as_of": "2026-04-01"},
        ],
        "mrp_brands.json": [
            {"brand": "dolo", "key": "paracetamol|650mg|tablet", "mrp_per_unit": 2.2,
             "source_url": "https://example.gov.in/mrp", "as_of": "2026-01-01"},
        ],
        "jan_aushadhi.json": [
            {"key": "paracetamol|650mg|tablet", "name": "Paracetamol 650 (JA)", "unit_price": 0.5,
             "source_url": "https://janaushadhi.gov.in/x", "as_of": "2026-01-01"},
        ],
        "gst_rates.json": [
            {"category": "medicaments", "hsn_prefix": "3004", "rate": 5.0,
             "source_url": "https://cbic.gov.in/x", "as_of": "2025-09-22"},
        ],
    }
    for name, data in files.items():
        (tmp_path / name).write_text(json.dumps(data))
    return Reference.from_dir(tmp_path)


IN_META = BillMeta(pharmacy_name="Test", gstin="27ABCDE1234F1Z5", state="MH")


def line(name="Paracetamol 650 Tab 15's", amount=30.0, **kw) -> BillLineItem:
    return BillLineItem(line_no=kw.pop("line_no", 1), name_raw=name, qty=kw.pop("qty", 1), amount=amount, **kw)


# ---------- parsing ----------
@pytest.mark.parametrize("raw,expected", [
    ("Dolo 650 Tab 15's", ("dolo", "650mg", "tablet", 15)),
    ("Azithral 500 1x3", ("azithral", "500mg", None, 3)),
    ("Pan-D Cap", ("pan d", None, "capsule", None)),
    ("Augmentin 625 Duo", ("augmentin duo", "625mg", None, None)),
    ("Amoxicillin 500 mg Capsule strip of 10", ("amoxicillin", "500mg", "capsule", 10)),
    ("Calpol Syrup 120mg 60 ml", ("calpol", "120mg", "syrup", None)),
])
def test_parse_line(raw, expected):
    p = parse_line(raw)
    assert (p.name, p.strength, p.form, p.pack) == expected


def test_strength_mismatch_never_matches(ref):
    assert match_line("Paracetamol 500 Tab 15's", ref).key is None


def test_brand_matches_through_brand_table(ref):
    m = match_line("Dolo 650 Tab 15's", ref)
    assert m.key == "paracetamol|650mg|tablet" and m.brand == "dolo"


# ---------- region (D-008) ----------
def test_region_markers_beat_viewer_country():
    assert detect_region(IN_META, [], "US") == "IN"
    assert detect_region(BillMeta(pincode="411001"), [], "US") == "IN"
    assert detect_region(BillMeta(), [line("Dolo 650 Rs 30")], "US") == "IN"


def test_region_viewer_country_then_india_default():
    assert detect_region(BillMeta(), [line()], "us") == "US"
    assert detect_region(BillMeta(), [line()], None) == "IN"


def test_us_bill_unsupported_region(ref):
    [f] = check_charges(BillMeta(city="Austin"), [line(amount=999)], "US", ref=ref)
    assert f.status == "UNSUPPORTED_REGION" and f.user_verdict == "CANNOT_VERIFY"
    assert f.next_step.code == "CANNOT_VERIFY_TIPS"


# ---------- rules ----------
def test_over_ceiling_is_overcharged_with_amount(ref):
    # 45 incl. 5% GST for 15 tabs → 2.857/tab excl. GST > 2.0 × 1.02. Allowed = 2.0 × 15 × 1.05 = 31.50
    [f] = check_charges(IN_META, [line(amount=45.0, gst_rate=5.0)], None, ref=ref)
    assert f.status == "OVER_CEILING" and f.user_verdict == "OVERCHARGED"
    assert f.overcharge_amount == 13.5
    assert f.next_step.code == "REFUND_THEN_NPPA" and "₹13.5" in f.next_step.text
    assert f.next_step.params["notification"] == URL
    assert f.billed_unit == 3.0 and f.matched_key == "paracetamol|650mg|tablet"


def test_fair(ref):
    [f] = check_charges(IN_META, [line(amount=30.0, gst_rate=5.0)], None, ref=ref)
    assert f.status == "FAIR" and f.user_verdict == "FAIR" and f.next_step.code == "NO_ACTION"


def test_within_ceiling_tolerance_is_fair(ref):
    # 2.03/tab excl. GST is inside the 2% tolerance
    [f] = check_charges(IN_META, [line(amount=round(2.03 * 15 * 1.05, 2), gst_rate=5.0)], None, ref=ref)
    assert f.status == "FAIR"


def test_unknown_drug_cannot_verify(ref):  # Review Focus 5
    [f] = check_charges(IN_META, [line("Zyxoflam 250 Tab 10's", amount=10.0)], None, ref=ref)
    assert f.status == "UNMATCHED" and f.user_verdict == "CANNOT_VERIFY"


def test_matched_but_unknown_pack_size_is_not_fair(ref):
    [f] = check_charges(IN_META, [line("Amoxicillin 500 Cap", amount=999.0)], None, ref=ref)
    assert f.status == "UNMATCHED" and f.user_verdict == "CANNOT_VERIFY"


def test_above_printed_mrp(ref):
    [f] = check_charges(IN_META, [line("Amoxicillin 500 Cap", amount=90.0, qty=2, mrp=40.0)], None, ref=ref)
    assert f.status == "ABOVE_MRP" and f.overcharge_amount == 10.0
    assert f.next_step.code == "REFUND_THEN_LEGAL_METROLOGY"


def test_wrong_gst(ref):
    # 12% charged instead of 5%: taxable 28 → excess 7% of 28 = 1.96
    [f] = check_charges(IN_META, [line(amount=31.36, gst_rate=12.0, units_per_pack=15)], None, ref=ref)
    assert f.status == "WRONG_GST" and f.overcharge_amount == 1.96
    assert f.next_step.code == "GST_DISPUTE" and f.next_step.params["official_rate"] == 5.0


def test_gst_from_amount_column(ref):
    [f] = check_charges(IN_META, [line(amount=33.6, gst_amount=3.6)], None, ref=ref)
    assert f.status == "WRONG_GST"  # 3.6 / 30 = 12%


def test_multiple_findings_most_severe_wins_and_amounts_not_summed(ref):
    [f] = check_charges(IN_META, [line(amount=50.4, gst_rate=12.0)], None, ref=ref)
    statuses = {c.status for c in f.checks}
    assert {"OVER_CEILING", "WRONG_GST"} <= statuses
    assert f.status == "OVER_CEILING"
    assert f.overcharge_amount == max(c.amount for c in f.checks if c.amount)


def test_brand_mrp_and_jan_aushadhi_alternative(ref):
    [f] = check_charges(IN_META, [line("Dolo 650 Tab 15's", amount=30.0, gst_rate=5.0)], None, ref=ref)
    assert f.status == "FAIR"
    assert f.cheaper_alternative["saving"] == 22.5  # 30 − 0.5 × 15


def test_unknown_gst_assumes_max_so_never_inflates(ref):
    # 36 with unknown GST → assume 12%: 32.14 excl. → 2.14/tab > 2.04 → allowed 2 × 15 × 1.12 = 33.60
    [f] = check_charges(BillMeta(), [line(amount=36.0)], None, ref=Reference(ceiling=ref.ceiling))
    assert f.status == "OVER_CEILING" and f.overcharge_amount == 2.4


def test_one_bad_line_does_not_sink_the_bill(ref, monkeypatch):
    real = rules.check_line

    def flaky(ln, r, region):
        if ln.line_no == 2:
            raise ValueError("boom")
        return real(ln, r, region)

    monkeypatch.setattr(rules, "check_line", flaky)
    out = check_charges(IN_META, [line(amount=30.0, gst_rate=5.0), line(line_no=2)], None, ref=ref)
    assert [f.status for f in out] == ["FAIR", "UNMATCHED"]


def test_empty_reference_dir_loads(tmp_path):
    [f] = check_charges(IN_META, [line()], None, ref=Reference.from_dir(tmp_path))
    assert f.user_verdict == "CANNOT_VERIFY"
