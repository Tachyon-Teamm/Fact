from backend.verify.textcheck import deep_link, normalize, verify_quote, verify_span

PASSAGE = (
    "Claim: The Government is giving Rs 5000 to every woman.\n\n"
    "PIB Fact Check: This claim is “fake”. No such scheme has been announced by the  Government of India."
)


def test_normalize_unifies_quotes_dashes_space_and_case():
    assert normalize("  “Hello”—World \n Test ") == '"hello"-world test'


def test_exact_quote_verified_with_offsets_into_original_text():
    q = "No such scheme has been announced by the Government of India."
    ok, start, end = verify_quote(q, PASSAGE)
    assert ok
    # the double space in the source is kept in the returned slice: offsets point at the original text
    assert PASSAGE[start:end] == "No such scheme has been announced by the  Government of India."


def test_curly_vs_straight_quotes_verified():
    ok, start, end = verify_quote('This claim is "fake".', PASSAGE)
    assert ok and PASSAGE[start:end] == "This claim is “fake”."


def test_case_and_whitespace_differences_verified():
    assert verify_quote("no such SCHEME has been\nannounced", PASSAGE)[0]


def test_small_typo_verified_by_fuzzy_match():
    assert verify_quote("No such scheme has ben announced by the Government of India", PASSAGE)[0]


def test_paraphrase_fails():  # Review Focus 2
    ok, _, _ = verify_quote("The government has not launched any such scheme for women.", PASSAGE)
    assert not ok


def test_dropped_negation_fails_even_if_close():
    ok, _, _ = verify_quote("Such scheme has been announced by the Government of India.", PASSAGE)
    assert not ok


def test_changed_number_fails_even_if_close():
    ok, _, _ = verify_quote("The Government is giving Rs 500 to every woman.", PASSAGE)
    assert not ok


def test_too_short_quote_fails():
    assert not verify_quote("fake", PASSAGE)[0]


def test_empty_quote_fails():
    assert verify_quote("", PASSAGE) == (False, 0, 0)


def test_quote_longer_than_passage_fails():
    assert not verify_quote(PASSAGE + " And more invented words here.", PASSAGE)[0]


def test_span_found_in_input():
    inp = "Forwarded: Government is giving Rs 5000 to every woman. Register at this link today!"
    assert verify_span("Government is giving Rs 5000 to every woman", inp)
    assert verify_span("government is giving rs 5000 to every woman.", inp)


def test_span_not_in_input():
    inp = "Forwarded: Government is giving Rs 5000 to every woman."
    assert not verify_span("The PM said every man gets a free phone", inp)


def test_deep_link_short_quote_encodes_spaces():
    assert deep_link("https://pib.gov.in/x", "No such scheme") == "https://pib.gov.in/x#:~:text=No%20such%20scheme"


def test_deep_link_long_quote_uses_range_and_encodes_dash_and_comma():
    link = deep_link("https://who.int/a#old", "Vaccines are safe, well-tested and do not cause autism in children.")
    assert link == ("https://who.int/a#:~:text=Vaccines%20are%20safe%2C%20well%2Dtested,"
                    "cause%20autism%20in%20children.")


def test_exact_substring_that_cuts_off_a_negation_fails():
    ok, _, _ = verify_quote("such scheme has been announced by the Government of India.", PASSAGE)
    assert not ok


def test_deep_link_pdf_page():
    assert deep_link("https://nppa.gov.in/a.pdf", "x y z", page=3) == "https://nppa.gov.in/a.pdf#page=3"
    assert deep_link("https://nppa.gov.in/a.PDF?v=1", "x y z") == "https://nppa.gov.in/a.PDF?v=1"


HINDI = "पीआईबी फैक्ट चेक: यह दावा फ़र्ज़ी है। भारत सरकार ने ऐसी कोई योजना शुरू नहीं की है। हर महिला को ₹५००० नहीं मिलेंगे।"


def test_hindi_exact_quote_verified():
    ok, s, e = verify_quote("भारत सरकार ने ऐसी कोई योजना शुरू नहीं की है।", HINDI)
    assert ok and HINDI[s:e] == "भारत सरकार ने ऐसी कोई योजना शुरू नहीं की है।"


def test_hindi_dropped_negation_fails():
    assert not verify_quote("भारत सरकार ने ऐसी कोई योजना शुरू की है।", HINDI)[0]


def test_indian_digits_equal_ascii_digits_and_changed_number_fails():
    assert verify_quote("हर महिला को ₹5000 नहीं मिलेंगे", HINDI)[0]
    assert not verify_quote("हर महिला को ₹500 नहीं मिलेंगे", HINDI)[0]


def test_nukta_forms_normalize_equal():
    assert normalize("फ़र्ज़ी") == normalize("फ\u093cर्ज\u093cी")
