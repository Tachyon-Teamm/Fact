"""Bill charge checks: pure arithmetic against official data (ARCHITECTURE §8.7, D-008).

Rules, most severe first:
    OVER_CEILING        billed unit price (excl. GST) > NPPA ceiling × (1 + tolerance)      → OVERCHARGED
    ABOVE_MRP           price per pack > printed MRP (or official brand MRP per unit)       → OVERCHARGED
    WRONG_GST           GST charged > official rate + 0.5 pp                                 → OVERCHARGED
    HIGHER_THAN_TYPICAL billed unit > 1.25 × median MRP                                     → FAIR (+ tip)
    FAIR                at least one official check ran and none fired                      → FAIR
    UNMATCHED           no match, or nothing official to compare against                    → CANNOT_VERIFY
    UNSUPPORTED_REGION  the bill is from a country we have no data for                      → CANNOT_VERIFY

Errors are biased towards CANNOT_VERIFY: if the pack size is unknown we do not guess it, because dividing by
the wrong unit count invents overcharges.
"""

from __future__ import annotations

import logging
import re

from backend.common.config import load
from backend.common.models import BillLineItem, BillMeta, ChargeCheck, ChargeFinding, OfficialRef
from backend.price.match import Reference, default_reference, match_line, split_key
from backend.verify.next_steps import for_charge

log = logging.getLogger(__name__)

SEVERITY = ["OVER_CEILING", "ABOVE_MRP", "WRONG_GST", "HIGHER_THAN_TYPICAL", "FAIR", "UNMATCHED",
            "UNSUPPORTED_REGION"]
_OVERCHARGE = {"OVER_CEILING", "ABOVE_MRP", "WRONG_GST"}

GSTIN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
PINCODE = re.compile(r"^\s*[1-9]\d{2}\s?\d{3}\s*$")
RUPEE = re.compile(r"₹|\bRs\.?\b|\bINR\b", re.IGNORECASE)
INDIAN_STATES = {
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh", "goa", "gujarat", "haryana",
    "himachal pradesh", "jharkhand", "karnataka", "kerala", "madhya pradesh", "maharashtra", "manipur",
    "meghalaya", "mizoram", "nagaland", "odisha", "punjab", "rajasthan", "sikkim", "tamil nadu", "telangana",
    "tripura", "uttar pradesh", "uttarakhand", "west bengal", "delhi", "jammu and kashmir", "ladakh",
    "puducherry", "chandigarh", "andaman and nicobar islands", "lakshadweep",
    "dadra and nagar haveli and daman and diu",
    "ap", "ar", "as", "br", "cg", "ga", "gj", "hr", "hp", "jh", "ka", "kl", "mp", "mh", "mn", "ml", "mz", "nl",
    "od", "or", "pb", "rj", "sk", "tn", "ts", "tg", "tr", "up", "uk", "wb", "dl", "jk", "la", "py", "ch",
}
SUPPORTED_REGIONS = {"IN"}


def detect_region(meta: BillMeta, lines: list[BillLineItem], viewer_country: str | None) -> str:
    """D-008: bill markers first, then the viewer's country, then India."""
    if meta.gstin and GSTIN.search(meta.gstin.upper()):
        return "IN"
    if meta.pincode and PINCODE.match(meta.pincode):
        return "IN"
    if meta.state and meta.state.strip().lower() in INDIAN_STATES:
        return "IN"
    if any(RUPEE.search(x.name_raw) for x in lines):
        return "IN"
    if viewer_country:
        return viewer_country.strip().upper()
    return "IN"


def _r2(x: float) -> float:
    return round(x + 0.0, 2)


def _gst_ref(ref: Reference, hsn: str | None) -> dict | None:
    """Longest HSN-prefix match; a medicine line with no HSN falls back to 3004 (medicaments)."""
    hsn = (hsn or load("engine")["price"]["default_hsn"]).replace(" ", "")
    best = None
    for r in ref.gst:
        p = str(r.get("hsn_prefix", ""))
        if p and hsn.startswith(p) and (best is None or len(p) > len(str(best["hsn_prefix"]))):
            best = r
    return best


def _charged_gst_rate(line: BillLineItem) -> float | None:
    if line.gst_rate is not None:
        return line.gst_rate
    if line.gst_amount is not None and line.amount > line.gst_amount > 0:
        return 100 * line.gst_amount / (line.amount - line.gst_amount)
    return None


def _finding(line: BillLineItem, region: str, status: str, **kw) -> ChargeFinding:
    verdict = "OVERCHARGED" if status in _OVERCHARGE else "FAIR" if status in ("FAIR", "HIGHER_THAN_TYPICAL") \
        else "CANNOT_VERIFY"
    params = kw.pop("params", {})
    return ChargeFinding(line_no=line.line_no, name_raw=line.name_raw, region=region, status=status,
                         user_verdict=verdict, next_step=for_charge(status, params), **kw)


def check_line(line: BillLineItem, ref: Reference, region: str) -> ChargeFinding:
    cfg = load("engine")["price"]
    if region not in SUPPORTED_REGIONS:
        return _finding(line, region, "UNSUPPORTED_REGION", checks=[ChargeCheck(status="UNSUPPORTED_REGION")])

    m = match_line(line.name_raw, ref)
    if m.key is None:
        return _finding(line, region, "UNMATCHED", checks=[ChargeCheck(status="UNMATCHED")])

    qty = line.qty if line.qty and line.qty > 0 else 1.0
    per_pack = line.units_per_pack or (m.parsed.pack if m.parsed else None)
    units = qty * per_pack if per_pack else None
    item = line.name_raw

    # GST: separate it from the amount (bills print GST-inclusive amounts).
    official_gst = _gst_ref(ref, line.hsn)
    charged_rate = _charged_gst_rate(line)
    if line.gst_amount is not None:
        amount_excl = line.amount - line.gst_amount
    elif charged_rate is not None:
        amount_excl = line.amount / (1 + charged_rate / 100)
    elif official_gst is not None:
        amount_excl = line.amount / (1 + official_gst["rate"] / 100)
    else:
        # unknown GST: assume the highest plausible rate, so we under-, never over-, report an overcharge
        amount_excl = line.amount / (1 + cfg["assumed_max_gst_pct"] / 100)
    gst_for_ceiling = charged_rate if charged_rate is not None else (
        official_gst["rate"] if official_gst else cfg["assumed_max_gst_pct"])

    checks: list[ChargeCheck] = []
    amounts: dict[str, float] = {}
    params: dict[str, dict] = {}
    billed_unit = _r2(line.amount / units) if units else None

    # 1) NPPA ceiling (per unit)
    ceiling = ref.ceiling.get(m.key)
    if ceiling and units:
        c = float(ceiling["ceiling_per_unit"])
        unit_excl = (line.amount if ceiling.get("includes_gst") else amount_excl) / units
        cref = OfficialRef(type="ceiling", value=c, source_url=ceiling["source_url"], as_of=ceiling["as_of"],
                           quote=ceiling.get("quote"))
        if c > 0 and unit_excl > c * (1 + cfg["ceiling_tolerance"]):
            allowed = c * units * (1 if ceiling.get("includes_gst") else 1 + gst_for_ceiling / 100)
            over = _r2(line.amount - allowed)
            if over > 0:
                checks.append(ChargeCheck(status="OVER_CEILING", ref=cref, amount=over))
                amounts["OVER_CEILING"] = over
                params["OVER_CEILING"] = {"amount": over, "item": item, "ceiling": c,
                                          "notification": ceiling["source_url"]}
            else:
                checks.append(ChargeCheck(status="FAIR", ref=cref))
        else:
            checks.append(ChargeCheck(status="FAIR", ref=cref))

    # 2) MRP: printed MRP per pack, else the official brand MRP per unit
    brand = ref.brands.get(m.brand) if m.brand else None
    if line.mrp:
        per_pack_paid = line.amount / qty
        if per_pack_paid > line.mrp * (1 + cfg["mrp_tolerance"]):
            over = _r2((per_pack_paid - line.mrp) * qty)
            mref = OfficialRef(type="mrp", value=line.mrp, source_url="printed on the bill", as_of="bill")
            checks.append(ChargeCheck(status="ABOVE_MRP", ref=mref, amount=over))
            amounts["ABOVE_MRP"] = over
            params["ABOVE_MRP"] = {"amount": over, "item": item, "mrp": line.mrp}
    elif brand and brand.get("mrp_per_unit") and units:
        mrp_u = float(brand["mrp_per_unit"])
        mref = OfficialRef(type="mrp", value=mrp_u, source_url=brand["source_url"], as_of=brand["as_of"])
        if line.amount / units > mrp_u * (1 + cfg["mrp_tolerance"]):
            over = _r2(line.amount - mrp_u * units)
            checks.append(ChargeCheck(status="ABOVE_MRP", ref=mref, amount=over))
            amounts["ABOVE_MRP"] = over
            params["ABOVE_MRP"] = {"amount": over, "item": item, "mrp": mrp_u}
        else:
            checks.append(ChargeCheck(status="FAIR", ref=mref))

    # 3) GST rate
    if official_gst is not None and charged_rate is not None:
        off = float(official_gst["rate"])
        gref = OfficialRef(type="gst_rate", value=off, source_url=official_gst["source_url"],
                           as_of=official_gst["as_of"])
        if charged_rate > off + cfg["gst_tolerance_pp"]:
            over = _r2(amount_excl * (charged_rate - off) / 100)
            checks.append(ChargeCheck(status="WRONG_GST", ref=gref, amount=over))
            amounts["WRONG_GST"] = over
            params["WRONG_GST"] = {"charged_rate": _r2(charged_rate), "official_rate": off, "amount": over}
        else:
            checks.append(ChargeCheck(status="FAIR", ref=gref))

    # 4) typical price
    median = ref.median.get(m.key)
    if median and units and median.get("median_mrp_per_unit"):
        med = float(median["median_mrp_per_unit"])
        if line.amount / units > med * cfg["typical_multiplier"]:
            checks.append(ChargeCheck(status="HIGHER_THAN_TYPICAL", amount=_r2(line.amount - med * units),
                                      ref=OfficialRef(type="median_mrp", value=med,
                                                      source_url=median["source_url"], as_of=median["as_of"])))

    if not checks:  # matched, but nothing official to compare with (or pack size unknown) → never FAIR
        return _finding(line, region, "UNMATCHED", matched_key=m.key, match_score=m.score,
                        billed_unit=billed_unit, checks=[ChargeCheck(status="UNMATCHED")])

    status = min((c.status for c in checks), key=SEVERITY.index)
    overcharge = max(amounts.values()) if amounts else None  # overlapping checks: never add them up

    alt = None
    ja = ref.jan_aushadhi.get(m.key)
    if ja and units:
        saving = _r2(line.amount - float(ja["unit_price"]) * units)
        if saving > 0:
            alt = {"name": ja["name"], "unit_price": ja["unit_price"], "saving": saving,
                   "source_url": ja.get("source_url"), "as_of": ja.get("as_of")}

    return _finding(line, region, status, matched_key=m.key, match_score=m.score, billed_unit=billed_unit,
                    checks=checks, overcharge_amount=overcharge, cheaper_alternative=alt,
                    params=params.get(status, {}))


def check_charges(meta: BillMeta, lines: list[BillLineItem], viewer_country: str | None,
                  ref: Reference | None = None) -> list[ChargeFinding]:
    """One ChargeFinding per bill line. Never raises for one bad line: it becomes CANNOT_VERIFY."""
    ref = ref or default_reference()
    region = detect_region(meta, lines, viewer_country)
    out = []
    for line in lines:
        try:
            out.append(check_line(line, ref, region))
        except Exception as e:  # noqa: BLE001 — one malformed line must not sink the bill
            log.warning("charge check failed for line %s: %s", line.line_no, type(e).__name__)  # never bill text
            out.append(_finding(line, region, "UNMATCHED", checks=[ChargeCheck(status="UNMATCHED")]))
    return out


__all__ = ["check_charges", "detect_region", "split_key"]
