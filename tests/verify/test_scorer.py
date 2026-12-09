from datetime import UTC, datetime, timedelta

import pytest

from backend.common.models import Passage, StanceLabel
from backend.verify.scorer import recency, score, weight

NOW = datetime(2026, 12, 10, tzinfo=UTC)
FRESH = NOW - timedelta(days=10)


def lab(stance="REFUTES", conf="high", tier="T1", verified=True, published=FRESH, pid="p"):
    s = StanceLabel(passage_id=pid, stance=stance, confidence=conf, quote="q", quote_verified=verified)
    p = Passage(passage_id=pid, url=f"https://x/{pid}", domain="x", title="t", publisher="p", tier=tier,
                published_at=published, fetched_at=NOW, text="t", origin="corpus")
    return s, p


def test_no_evidence_cannot_verify():
    label, conf, reasons, scores = score([], "scheme", NOW)
    assert label == "CANNOT_VERIFY" and conf == 0.0 and reasons == ["NO_OFFICIAL_EVIDENCE"]
    assert scores == {"S_sup": 0.0, "S_ref": 0.0, "W": 0.0, "net": 0.0}


def test_one_t1_refutes_high_verified_is_false():
    label, _, reasons, scores = score([lab("REFUTES")], "scheme", NOW)
    assert label == "FALSE" and reasons == [] and scores["net"] == -1.0


def test_one_t1_supports_high_verified_is_true():
    assert score([lab("SUPPORTS")], "scheme", NOW)[0] == "TRUE"


def test_one_t1_supports_low_cannot_verify():
    label, _, reasons, scores = score([lab("SUPPORTS", conf="low")], "scheme", NOW)
    assert label == "CANNOT_VERIFY" and scores["W"] < 0.8 and "NO_OFFICIAL_EVIDENCE" in reasons


def test_weight_below_min_weight_is_cannot_verify():
    from backend.common.config import load

    labels = [lab("REFUTES", "low", pid="a"), lab("REFUTES", "low", pid="b")]
    label, _, _, scores = score(labels, "scheme", NOW)
    expect_cv = scores["W"] < load("scorer")["min_weight"]
    assert (label == "CANNOT_VERIFY") == expect_cv


def test_two_t1_refutes_is_false():
    assert score([lab("REFUTES", pid="a"), lab("REFUTES", "med", pid="b")], "scheme", NOW)[0] == "FALSE"


def test_ctx_only_refutes_high_cannot_verify():  # Review Focus 1
    labels = [lab("REFUTES", tier="CTX", pid=str(i)) for i in range(5)]
    label, conf, reasons, _ = score(labels, "scheme", NOW)
    assert label == "CANNOT_VERIFY" and conf == 0.0
    assert reasons == ["NO_OFFICIAL_EVIDENCE", "FACTCHECKERS_ONLY"]


def test_unverified_quote_is_ignored():
    label, _, _, scores = score([lab("SUPPORTS", verified=False), lab("REFUTES")], "scheme", NOW)
    assert label == "FALSE" and scores["S_sup"] == 0.0


def test_not_enough_info_is_ignored():
    assert score([lab("NOT_ENOUGH_INFO")], "scheme", NOW)[0] == "CANNOT_VERIFY"


def test_t1_support_and_t1_refute_is_misleading_disagree():
    label, conf, reasons, _ = score([lab("SUPPORTS", pid="a"), lab("REFUTES", pid="b")], "scheme", NOW)
    assert label == "MISLEADING" and reasons == ["OFFICIAL_SOURCES_DISAGREE"] and conf == 0.0


def test_partial_support_is_misleading():
    # S_sup 0.9 vs S_ref 0.6: enough weight, but net ≈ 0.2 → not decisive
    label, _, reasons, _ = score([lab("SUPPORTS", pid="a"), lab("REFUTES", "med", pid="b")], "scheme", NOW)
    assert label == "MISLEADING" and reasons == ["PARTIAL_SUPPORT"]


def test_strong_side_wins_over_weak_side():
    labels = [lab("REFUTES", pid="a"), lab("REFUTES", pid="b"), lab("SUPPORTS", "low", pid="c")]
    assert score(labels, "scheme", NOW)[0] == "FALSE"


def test_statistic_four_years_old_weight_quartered():
    assert recency(NOW - timedelta(days=round(4 * 365.25)), "statistic", NOW) == pytest.approx(0.25, abs=1e-3)


def test_historical_has_no_decay():
    assert recency(NOW - timedelta(days=365 * 80), "historical", NOW) == 1.0


def test_undated_gets_fixed_penalty():
    assert recency(None, "statistic", NOW) == 0.8
    s, p = lab(published=None)
    assert weight(s, p, "scheme", NOW) == pytest.approx(0.9 * 0.8)


def test_future_date_does_not_boost():
    assert recency(NOW + timedelta(days=30), "statistic", NOW) == 1.0


def test_naive_datetime_is_treated_as_utc():
    assert recency(datetime(2024, 12, 10), "statistic", NOW) == pytest.approx(0.5, abs=1e-2)


def test_stale_statistic_falls_to_cannot_verify():
    old = NOW - timedelta(days=365 * 6)
    assert score([lab("REFUTES", published=old)], "statistic", NOW)[0] == "CANNOT_VERIFY"


def test_t1b_counts_only_for_health_and_scientific():
    assert score([lab("REFUTES", tier="T1b", pid="a"), lab("REFUTES", tier="T1b", pid="b")], "health", NOW)[0] == "FALSE"
    assert score([lab("REFUTES", tier="T1b", pid="a"), lab("REFUTES", tier="T1b", pid="b")], "scheme", NOW)[0] == "CANNOT_VERIFY"


def test_confidence_formula():
    # three high T1 refutes: W = 2.7, net = -1 → round(min(1, 0.9)·1, 2) = 0.9
    labels = [lab("REFUTES", pid=str(i), published=NOW) for i in range(3)]
    assert score(labels, "scheme", NOW)[1] == 0.9
    # five: W = 4.5 → capped at 1.0
    assert score([lab("REFUTES", pid=str(i), published=NOW) for i in range(5)], "scheme", NOW)[1] == 1.0
    # one: W = 0.9 → 0.3
    assert score([lab("REFUTES", published=NOW)], "scheme", NOW)[1] == 0.3


def test_unknown_claim_type_uses_other_half_life():
    assert recency(NOW - timedelta(days=round(3 * 365.25)), "weird", NOW) == pytest.approx(0.5, abs=1e-3)
