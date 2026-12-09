"""Shared contract for all three workstreams (BUILD-3H.md §3, ENGINE.md).

FROZEN for the hackathon. Do not edit in a feature commit. A change needs a
`contract:` commit agreed by A, B and C, plus regenerated fixtures
(`python -m backend.common.fixtures`).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# ---------- vocabularies (PRODUCT §5.2, ENGINE §4.5) ----------
ClaimLabel = Literal["TRUE", "FALSE", "MISLEADING", "CANNOT_VERIFY"]
ChargeVerdict = Literal["OVERCHARGED", "FAIR", "CANNOT_VERIFY"]
Stance = Literal["SUPPORTS", "REFUTES", "NOT_ENOUGH_INFO"]
Confidence = Literal["high", "med", "low"]
Tier = Literal["T1", "T1b", "CTX"]
InputKind = Literal["text", "image", "pdf", "url", "youtube", "bill"]
StepName = Literal[
    "reading", "finding_claims", "searching", "ranking", "checking_quotes", "scoring", "pricing"
]
ClaimType = Literal[
    "statistic", "scientific", "health", "scheme", "financial", "historical", "event", "quote", "other"
]


# ---------- request / job (A) ----------
class CheckRequest(BaseModel):
    text: str | None = Field(default=None, max_length=20_000)
    url: str | None = None
    upload_key: str | None = None  # S3 key from POST /uploads
    content_type: str | None = None  # of the upload, e.g. image/jpeg, application/pdf
    client_id: str  # anonymous device id (no login, D-025)


class Step(BaseModel):
    name: StepName
    detail: str  # user-facing, e.g. "Searching 3 official sources"
    done: bool = False


# ---------- input (B) ----------
class Segment(BaseModel):
    seg_id: str
    text: str
    start_s: float | None = None  # YouTube timestamp
    page: int | None = None  # PDF page


class InputText(BaseModel):
    """What B's ingest returns: the readable text of any input."""

    kind: InputKind
    title: str | None = None
    source_url: str | None = None
    segments: list[Segment]
    is_bill: bool = False


# ---------- search (B produces corpus passages, C produces web passages) ----------
class Passage(BaseModel):
    passage_id: str  # sha256 of the passage text
    url: str
    domain: str
    title: str
    publisher: str
    tier: Tier
    published_at: datetime | None = None
    fetched_at: datetime
    text: str
    page: int | None = None
    char_start: int = 0
    char_end: int = 0
    snapshot_key: str | None = None  # S3 key of the archived page (D-024)
    origin: Literal["corpus", "web", "factcheck"]
    score: float = 0.0  # retrieval or rerank score, set by whoever ranked it last


# ---------- verification (C) ----------
class Claim(BaseModel):
    claim_id: str
    text: str  # "We checked": decontextualized
    span: str  # "You said": exact words from the input (D-028)
    claim_type: ClaimType = "other"
    entities: list[str] = []
    start_s: float | None = None
    page: int | None = None


class StanceLabel(BaseModel):
    passage_id: str
    stance: Stance
    confidence: Confidence
    quote: str
    quote_verified: bool
    grounding: float | None = None


class NextStep(BaseModel):
    code: str  # e.g. DONT_SHARE_REPORT, REFUND_THEN_NPPA (ARCHITECTURE §8.8)
    params: dict = {}
    text: str = ""  # rendered from config/next_steps.json by code, never by an LLM


class Citation(BaseModel):
    n: int
    url: str
    deep_link: str  # opens at the quoted sentence (D-024)
    domain: str
    publisher: str
    title: str
    quote: str
    published_at: datetime | None = None
    stance: Stance
    tier: Tier
    snapshot_key: str | None = None


class Trace(BaseModel):
    queries: list[str] = []
    searched: dict[str, int] = {}  # {"corpus": 30, "web": 12, "factcheck": 2}
    kept: list[dict] = []
    rejected: list[dict] = []  # {"url","reason"}
    scores: dict[str, float] = {}


class Verdict(BaseModel):
    claim: Claim
    label: ClaimLabel
    confidence: float
    citations: list[Citation] = []
    context_sources: list[Citation] = []  # fact-checkers etc., never scored
    reason_codes: list[str] = []
    next_step: NextStep
    trace: Trace


# ---------- bills (B parses, C checks; ARCHITECTURE §9) ----------
class BillMeta(BaseModel):
    pharmacy_name: str | None = None
    gstin: str | None = None
    city: str | None = None
    pincode: str | None = None
    state: str | None = None
    bill_date: str | None = None


class BillLineItem(BaseModel):
    line_no: int
    name_raw: str
    qty: float | None = None
    units_per_pack: float | None = None
    amount: float
    unit_price: float | None = None
    mrp: float | None = None
    gst_rate: float | None = None
    gst_amount: float | None = None
    hsn: str | None = None


class OfficialRef(BaseModel):
    type: Literal["ceiling", "mrp", "median_mrp", "gst_rate"]
    value: float
    source_url: str
    as_of: str
    quote: str | None = None


class ChargeCheck(BaseModel):
    status: Literal[
        "OVER_CEILING", "ABOVE_MRP", "WRONG_GST", "HIGHER_THAN_TYPICAL", "FAIR",
        "UNMATCHED", "UNSUPPORTED_REGION",
    ]
    ref: OfficialRef | None = None
    amount: float | None = None


class ChargeFinding(BaseModel):
    line_no: int
    name_raw: str
    matched_key: str | None = None  # generic|strength|form
    match_score: float = 0.0
    region: str = "IN"
    billed_unit: float | None = None
    checks: list[ChargeCheck] = []
    status: str  # most severe check
    user_verdict: ChargeVerdict
    overcharge_amount: float | None = None
    cheaper_alternative: dict | None = None  # {name, unit_price, saving}
    next_step: NextStep


# ---------- result ----------
class CheckResult(BaseModel):
    input_kind: InputKind
    title: str | None = None
    verdicts: list[Verdict] = []
    charges: list[ChargeFinding] = []
    bill_meta: BillMeta | None = None
    cost: dict = {}  # {"llm_calls", "input_tokens", "output_tokens", "est_usd"}


class Job(BaseModel):
    job_id: str
    status: Literal["queued", "running", "done", "error"]
    steps: list[Step] = []
    result: CheckResult | None = None
    error: str | None = None  # user-facing message
