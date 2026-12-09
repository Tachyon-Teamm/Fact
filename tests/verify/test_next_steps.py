from backend.verify.next_steps import for_charge, for_claim, render


def test_claim_codes():
    assert for_claim("FALSE", "scheme", "https://pib.gov.in/x").code == "DONT_SHARE_REPORT"
    assert for_claim("FALSE", "scheme", "https://pib.gov.in/x").params == {"official_url": "https://pib.gov.in/x"}
    assert for_claim("FALSE", "health").code == "CONSULT_DOCTOR"
    assert for_claim("MISLEADING", "health").code == "CONSULT_DOCTOR"
    assert for_claim("MISLEADING", "statistic").code == "CHECK_OFFICIAL_PORTAL"
    assert for_claim("TRUE", "scheme").code == "NO_ACTION"
    cv = for_claim("CANNOT_VERIFY", "scheme", searched=["q1"])
    assert cv.code == "CANNOT_VERIFY_TIPS" and cv.params == {"searched": ["q1"]}


def test_text_comes_from_config_never_llm():
    assert for_claim("TRUE", "x").text == "No action needed."


def test_charge_text_fills_params_and_keeps_missing_placeholders():
    s = for_charge("WRONG_GST", {"charged_rate": 12.0, "official_rate": 5.0, "amount": 1.96})
    assert s.text == "GST was charged at 12% instead of 5%. Ask for a corrected bill."
    assert render("REFUND_THEN_NPPA", {}).text.startswith("Ask the pharmacy for a refund of ₹{amount}")


def test_unknown_status_is_cannot_verify_tips():
    assert for_charge("UNMATCHED", {}).code == "CANNOT_VERIFY_TIPS"
