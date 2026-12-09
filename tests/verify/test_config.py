"""C's config files: a typo or an out-of-range threshold fails here, not at runtime in front of a judge."""

from backend.common.config import load
from backend.verify.claims import CLAIM_TYPES


def test_engine_config_keys_and_ranges():
    c = load("engine")
    assert 1 <= c["max_claims"] <= 10 and 1 <= c["max_queries_per_claim"] <= 6
    assert 1 <= c["corpus_k"] <= 100 and 1 <= c["web_results_per_query"] <= 100  # Exa max is 100
    assert 1 <= c["rerank_keep"] <= 20 and 1 <= c["max_per_domain"] <= c["rerank_keep"]
    assert 0.0 <= c["min_rerank"] < 1.0 and 0.0 <= c["grounding_min"] <= 1.0
    assert 80 <= c["quote_match_min"] <= 100 and 80 <= c["span_match_min"] <= 100
    assert c["quote_min_words"] >= 2 and c["span_min_words"] >= 2
    assert isinstance(c["cross_check"], bool)
    d = c["deadlines_s"]
    assert 0 < d["retrieval"] < d["claim"] <= 60
    p = c["price"]
    assert 80 <= p["match_min"] <= 100 and 0 <= p["ceiling_tolerance"] < 0.1 and 0 <= p["mrp_tolerance"] < 0.1
    assert 0 <= p["gst_tolerance_pp"] <= 2 and p["typical_multiplier"] > 1 and 0 < p["assumed_max_gst_pct"] <= 28


def test_scorer_config_covers_every_claim_type():
    c = load("scorer")
    assert set(c["confidence"]) == {"high", "med", "low"}
    assert c["confidence"]["high"] > c["confidence"]["med"] > c["confidence"]["low"] > 0
    assert set(CLAIM_TYPES) <= set(c["half_life_years"])
    assert all(v is None or v > 0 for v in c["half_life_years"].values())
    assert 0 < c["undated_recency"] <= 1 and c["min_weight"] > 0
    assert 0 < c["net_threshold"] <= 1 and c["disagree_min_each"] > 0


def test_source_weights_are_consistent():
    c = load("source_weights")
    assert c["tiers"]["CTX"] == 0 and c["tiers"]["T1"] >= c["tiers"]["T1b"] > 0
    lists = [set(c[t]) for t in ("T1", "T1b", "CTX")]
    assert not (lists[0] & lists[1]) and not (lists[0] & lists[2]) and not (lists[1] & lists[2])
    assert all(d == d.lower().strip() and "/" not in d for t in ("T1", "T1b", "CTX") for d in c[t])


def test_next_step_codes_c_emits_exist_in_a_config():
    codes = {"DONT_SHARE_REPORT", "CONSULT_DOCTOR", "NO_ACTION", "CHECK_OFFICIAL_PORTAL", "CANNOT_VERIFY_TIPS",
             "REFUND_THEN_NPPA", "REFUND_THEN_LEGAL_METROLOGY", "GST_DISPUTE"}
    assert codes <= set(load("next_steps"))
