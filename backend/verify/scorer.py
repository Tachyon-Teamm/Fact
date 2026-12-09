"""The verdict scorer: pure, deterministic Python (ENGINE §7, ARCHITECTURE §8.5). No network, no LLM.

    c = confidence weight             w = tier weight (CTX = 0; T1b only for scientific/health claims)
    r = 0.5 ** (age_years / half_life[claim_type])   (no half-life → 1; undated → undated_recency)
    S_sup = Σ w·r·c over verified SUPPORTS     S_ref = Σ w·r·c over verified REFUTES
    W = S_sup + S_ref                          net = (S_sup − S_ref) / W

All constants come from config/scorer.json and config/source_weights.json.
"""

from __future__ import annotations

from datetime import datetime, timezone

from backend.common.models import ClaimLabel, Passage, StanceLabel
from backend.common.config import load

# T1b (peer-reviewed research) counts only for these claim types (ARCHITECTURE §8.3).
T1B_CLAIM_TYPES = frozenset({"scientific", "health"})
_EPS = 1e-9  # so 0.9·1·0.9-style float noise never flips a threshold


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def recency(published_at: datetime | None, claim_type: str, now: datetime) -> float:
    cfg = load("scorer")
    if published_at is None:
        return cfg["undated_recency"]
    half_life = cfg["half_life_years"].get(claim_type, cfg["half_life_years"]["other"])
    if not half_life:
        return 1.0
    age_years = max(0.0, (_utc(now) - _utc(published_at)).total_seconds() / (365.25 * 86400))
    return 0.5 ** (age_years / half_life)


def tier_weight(tier: str, claim_type: str) -> float:
    if tier == "T1b" and claim_type not in T1B_CLAIM_TYPES:
        return 0.0
    return load("source_weights")["tiers"].get(tier, 0.0)


def weight(stance: StanceLabel, passage: Passage, claim_type: str, now: datetime) -> float:
    """w·r·c for one labelled passage; 0 if it doesn't count (unverified quote, NEI, CTX…)."""
    if not stance.quote_verified or stance.stance == "NOT_ENOUGH_INFO":
        return 0.0
    c = load("scorer")["confidence"][stance.confidence]
    return tier_weight(passage.tier, claim_type) * recency(passage.published_at, claim_type, now) * c


def score(
    labels: list[tuple[StanceLabel, Passage]], claim_type: str, now: datetime
) -> tuple[ClaimLabel, float, list[str], dict]:
    """(label, confidence, reason_codes, scores{S_sup, S_ref, W, net})."""
    cfg = load("scorer")
    s_sup = s_ref = 0.0
    for stance, passage in labels:
        w = weight(stance, passage, claim_type, now)
        if stance.stance == "SUPPORTS":
            s_sup += w
        elif stance.stance == "REFUTES":
            s_ref += w
    total = s_sup + s_ref
    net = (s_sup - s_ref) / total if total > 0 else 0.0
    scores = {"S_sup": round(s_sup, 4), "S_ref": round(s_ref, 4), "W": round(total, 4), "net": round(net, 4)}

    reasons: list[str] = []
    label: ClaimLabel
    if total < cfg["min_weight"] - _EPS:
        label = "CANNOT_VERIFY"
        reasons.append("NO_OFFICIAL_EVIDENCE")
        if any(s.stance != "NOT_ENOUGH_INFO" and s.quote_verified and p.tier == "CTX" for s, p in labels):
            reasons.append("FACTCHECKERS_ONLY")  # Review Focus 1: context sources never decide a verdict
        return label, 0.0, reasons, scores

    th = cfg["net_threshold"]
    if min(s_sup, s_ref) >= cfg["disagree_min_each"] - _EPS and abs(net) < th - _EPS:
        label = "MISLEADING"
        reasons.append("OFFICIAL_SOURCES_DISAGREE")
    elif net >= th - _EPS:
        label = "TRUE"
    elif net <= -th + _EPS:
        label = "FALSE"
    else:
        label = "MISLEADING"
        reasons.append("PARTIAL_SUPPORT")
    confidence = round(min(1.0, total / 3) * abs(net), 2)
    return label, confidence, reasons, scores
