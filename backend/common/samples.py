"""Sample objects that the stubs return, so every workstream can build before the others land.

The content is illustrative only: no real prices, no real quotes. It is shown in the UI only while USE_STUBS is on.
"""

from datetime import datetime, timezone

from backend.common.models import (
    BillLineItem, BillMeta, ChargeCheck, ChargeFinding, CheckResult, Citation, Claim,
    InputText, NextStep, Passage, Segment, Trace, Verdict,
)

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)
SAMPLE_TEXT = "Forwarded: Government is giving Rs 5000 to every woman. Register at this link today!"


def sample_input() -> InputText:
    return InputText(kind="text", segments=[Segment(seg_id="s1", text=SAMPLE_TEXT)])


def sample_passages() -> list[Passage]:
    return [
        Passage(
            passage_id="sample-p1", url="https://pib.gov.in/sample-fact-check", domain="pib.gov.in",
            title="[SAMPLE] PIB Fact Check", publisher="PIB Fact Check", tier="T1", fetched_at=NOW,
            text="[SAMPLE] No such scheme has been announced by the Government of India.",
            origin="corpus", score=0.9,
        )
    ]


def sample_verdict() -> Verdict:
    claim = Claim(
        claim_id="c1", text="The Government of India gives Rs 5000 to every woman.",
        span="Government is giving Rs 5000 to every woman", claim_type="scheme",
        entities=["Government of India"],
    )
    cite = Citation(
        n=1, url="https://pib.gov.in/sample-fact-check",
        deep_link="https://pib.gov.in/sample-fact-check#:~:text=No%20such%20scheme",
        domain="pib.gov.in", publisher="PIB Fact Check", title="[SAMPLE] PIB Fact Check",
        quote="[SAMPLE] No such scheme has been announced by the Government of India.",
        published_at=NOW, stance="REFUTES", tier="T1",
    )
    return Verdict(
        claim=claim, label="FALSE", confidence=0.27, citations=[cite],
        reason_codes=["SAMPLE_DATA"],
        next_step=NextStep(code="DONT_SHARE_REPORT", params={"official_url": cite.url},
                           text="Don't share this forward. Report it to PIB Fact Check."),
        trace=Trace(
            queries=["Rs 5000 every woman scheme", "PIB fact check Rs 5000 women"],
            searched={"corpus": 30, "web": 5, "factcheck": 1},
            kept=[{"n": 1, "url": cite.url, "tier": "T1", "rerank": 0.81, "stance": "REFUTES",
                   "quote_verified": True}],
            rejected=[{"url": "https://example-blog.com/post", "reason": "not_allowlisted"}],
            scores={"S_sup": 0.0, "S_ref": 0.9, "W": 0.9, "net": -1.0},
        ),
    )


def sample_bill() -> tuple[BillMeta, list[BillLineItem]]:
    return (BillMeta(pharmacy_name="[SAMPLE] Pharmacy", city="Pune", state="MH"),
            [BillLineItem(line_no=1, name_raw="[SAMPLE] Paracetamol 650 Tab 15's", qty=1,
                          units_per_pack=15, amount=45.0)])


def sample_charge() -> ChargeFinding:
    return ChargeFinding(
        line_no=1, name_raw="[SAMPLE] Paracetamol 650 Tab 15's", matched_key="paracetamol|650mg|tablet",
        match_score=95, billed_unit=3.0,
        checks=[ChargeCheck(status="UNMATCHED")], status="UNMATCHED", user_verdict="CANNOT_VERIFY",
        next_step=NextStep(code="CANNOT_VERIFY_TIPS", text="[SAMPLE] No official price loaded yet."),
    )


def sample_result() -> CheckResult:
    return CheckResult(input_kind="text", verdicts=[sample_verdict()], cost={"llm_calls": 0, "est_usd": 0.0})


def sample_bill_result() -> CheckResult:
    meta, _ = sample_bill()
    return CheckResult(input_kind="bill", charges=[sample_charge()], bill_meta=meta)
