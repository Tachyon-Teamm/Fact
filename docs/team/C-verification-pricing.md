# Brief C: Verification & Pricing (the Decision Engine)

> ⚠️ **Superseded for the hackathon:** use [../tasks/README.md](../tasks/README.md) and your file in `docs/tasks/`. This v3 brief stays for after the hackathon.

> Prerequisites: [PRODUCT.md](../PRODUCT.md), [ARCHITECTURE.md](../ARCHITECTURE.md) §8, §9, §11, §14, §17, [DECISIONS.md](../DECISIONS.md), [00-overview.md](00-overview.md).

## Mission
Build the part that makes this **not an LLM wrapper**:
- Turn statements into checkable claims.
- Fetch evidence from **official primary sources**.
- Let a cheap LLM label the evidence, then **verify every quote in code**.
- **Decide the verdict with our deterministic scorer.**
- Check every bill line against the official **ceiling price, MRP and GST rate** with pure arithmetic.
- Pick the right **next step** for each result.

You also own the evaluation that proves to the judges that it works.

## In scope
- Claim extraction (Bedrock, batched)
- Query generation
- **Retrievers:**
  - `official_search` (allowlisted official domains)
  - `pubmed`
  - `factcheck_api` (context + leads only)
  - `wikipedia` (leads only)
- `config/source_weights.json` (tiers T1 / T1b / CTX)
- Stance labeler + **quote verification**
- **The verdict scorer** + unit tests
- ClaimCache (exact + semantic) and EvidenceCache
- Drug-name normalization (shared with B), matching, the region resolver
- **Charge checks** (ceiling / MRP / GST), Jan Aushadhi alternatives
- **Next-step codes** + choice of complaint authority
- `eval/`: labelled claims, bills, the runner and the report
- The Bedrock model benchmark
- **Your own AWS stack: `VerifyStack`**

## Out of scope
- Reading inputs and loading reference data: that's B. You consume `reference/india/`.
- UI, wording of next steps and complaints, orchestration: that's A. You return `NextStep{code, params}`; A turns it into words.

## Owned paths
`backend/verify/`, `backend/price/`, `eval/`, `prompts/{claim_extract,stance,drug_normalize}.md`, `config/{source_weights,scorer,price}.json`, `infra/stacks/verify_stack.py`, `tests/unit/verify|price/`

## Your AWS hosting & deployment responsibilities (`infra/stacks/verify_stack.py`)
Everything below runs in **your** stack, named `fc-{env}-…`, in `us-east-1`:
1. **Lambdas** (Python 3.12, arm64):
   - `ExtractClaims`, `VerifyClaim` (one claim per invocation; the Map state calls it), `VerifyClaimsSync` (the on-demand path, called by A's API)
   - `CheckCharges`
   - memory ~1 GB for `CheckCharges` (it loads reference JSON + rapidfuzz at cold start)
   - optionally provisioned concurrency 1 on `VerifyClaimsSync` for demo latency
2. **DynamoDB tables:** `ClaimCache` (TTL attribute `expires_at`), `EvidenceCache` (TTL 7 d), on-demand capacity.
3. **S3 Vectors index** `claims` (cosine, Titan v2 dimension) in A's vector bucket; publish its name to SSM `/fc/{env}/vectors/claims`.
4. **Secrets Manager:** `fc/{env}/google-factcheck-key` and `fc/{env}/websearch-key`. Read them once per cold start and cache them in memory.
5. **IAM:**
   - Bedrock `InvokeModel`/`Converse` only for the model IDs in `config/models.json`
   - read-only on `reference/india/` and `config/`
   - read/write on your tables and the `claims` index
6. **Outbound HTTPS** to official sites and APIs: Lambda runs outside a VPC (so it has internet access without a NAT gateway).
7. **Publish every Lambda ARN** to SSM `/fc/{env}/lambda/<Name>`.

## Interfaces you provide
```python
extract_claims(candidates: list[CandidateClaim] | None = None,
               text: str | None = None, segments: list[Segment] | None = None) -> list[Claim]
verify_claims(claims: list[Claim]) -> list[Verdict]        # never raises per claim → CANNOT_VERIFY + reason ERROR
check_charges(meta: BillMeta, lines: list[BillLineItem], viewer_country: str | None) -> list[ChargeFinding]
normalize_drug_name(raw: str) -> NormalizedDrug             # B's loaders import this
```
Ship `backend/verify/stub.py` and `backend/price/stub.py` (returning fixtures) at **Checkpoint 1**.

**You consume:**
- A's `backend/common/*`: `bedrock.converse_json`, `bedrock.embed`, `cost`, `config`, `models`
- B's `reference/india/*.json`. Until it exists, use a hand-written 20-drug sample in `tests/fixtures/reference_sample/`.

## Tasks (in order)

### Phase 1: The scorer (pure code, core IP; first)
1. `scorer.py`, exactly per ARCHITECTURE §8.5:
   - CTX evidence weight is 0; only `quote_verified` stances count
   - half-lives come from the claim type
   - fact-checker ratings add `reason_codes` but never change the label
   - output: `Verdict` with citations (≤ 3 per side), `context_sources`, `reason_codes`, `next_step`
2. **≥ 25 unit tests**, needing no network or LLM, including:
   - no evidence → CANNOT_VERIFY
   - CTX-only evidence (even if strongly refuting) → CANNOT_VERIFY + reason `FACTCHECKERS_*`
   - 2 T1 refutes → FALSE
   - T1 support + T1 refute → MISLEADING
   - stale statistic evidence decays
   - unverified quotes are ignored
   - T1b counts only for scientific/health claims
3. `next_steps.py`: the mapping from verdict or charge status to `NextStep{code, params}` per §8.8, with tests.

### Phase 2: Evidence (Checkpoint 2)
4. `retrieve/base.py`: the `Retriever` protocol; 5 s timeout, 2 retries, the EvidenceCache, a generic User-Agent (no personal info).
5. `retrieve/official_search.py`:
   - choose the web search provider (record it in DECISIONS.md); restrict queries to Tier-1 domains (e.g. `site:` filters or the provider's domain filter)
   - fetch each page, extract the ±2 paragraphs around the query terms
   - get `published_at` from page metadata or the notification date
   - PDFs (gazettes, notifications) → text extraction
6. `retrieve/pubmed.py`: E-utilities esearch → efetch abstracts. Only for `scientific`/`health` claims; tier T1b.
7. `retrieve/factcheck_api.py`:
   - Google Fact Check Tools → `context_sources` (tier CTX)
   - **follow any official-domain URLs it cites** and run them through official evidence extraction
8. `retrieve/wikipedia.py`: lead only; follow its references to official domains.
9. `query.py`: templates from entities, numbers and claim type; LLM query generation only when 0 results.
10. Caps: ≤ 6 evidence items per claim, ≤ 2 per domain.

### Phase 3: LLM steps (cheap model via `bedrock.converse_json`)
11. `extract.py` + `prompts/claim_extract.md`:
    - batches of 10; atomic, decontextualized claims; `claim_type` from §8.1; `checkable`
    - on-demand mode: "Did he really say X? Is it true?" → claim X, with the exact wording and timestamp taken from the matched segments
12. `stance.py` + `prompts/stance.md`: batches of 10 pairs → `stance`, `confidence`, verbatim `quote`.
13. **Quote verification:** normalize, then substring or `partial_ratio ≥ 90`. A failure → `NOT_ENOUGH_INFO`, `quote_verified=false`. Tests with fabricated quotes.
14. `pipeline.py` → `verify_claims`:
    1. cache (exact hash, then semantic ≥ 0.95)
    2. queries → retrieve → stance → score → next step
    3. write the cache (TTL per §8.6) + the claim vector

    Wrap each claim in try/except, so an error gives CANNOT_VERIFY with reason ERROR.
15. **Model benchmark:** candidates such as Amazon Nova Micro vs the current Claude Haiku on `eval/`. Pick by accuracy per dollar; record it in DECISIONS.md + `config/models.json` (via A).

### Phase 4: Charge checks (Checkpoint 4)
16. `normalize.py`: brand / strength / form / pack parsing (`"Dolo 650 Tab 15's"`, `"Augmentin 625 Duo"`, `"Pan-D Cap"`, `"Azithral 500 1x3"`); unit normalization. **Agree on the key format with B before they write loaders.**
17. `match.py`: load the reference JSON once per cold start; rapidfuzz on brand, then generic.
    - ≥ 88 match
    - 70–88 → LLM fallback (`prompts/drug_normalize.md`), which must map to an existing key
    - otherwise `UNMATCHED`
18. `region.py` (D-008):
    1. bill markers (₹/Rs, GSTIN regex, pincode, state) → IN
    2. `viewer_country`
    3. IN

    A country with no adapter → `UNSUPPORTED_REGION`. **Never use Indian data for another country.**
19. `sources/india.py`: implements `PriceSource` (`ceiling`, `brand_mrp`, `median_mrp`, `gst_rate`, `cheaper_alternative`). Each returns an `OfficialRef` (value, `source_url`, `as_of`, quote if available).
20. `compare.py`: per-unit maths, GST separated; runs **all** checks per line in this order:
    1. `OVER_CEILING` (×1.02 tolerance)
    2. `ABOVE_MRP`
    3. `WRONG_GST` (±0.5 pp)
    4. `HIGHER_THAN_TYPICAL` (> 1.25× median)
    5. `FAIR` / `UNMATCHED`

    The most severe check sets `status` and `user_verdict`. Also compute `overcharge_amount`, the alternative + saving, and `next_step`.
21. **≥ 20 unit tests:** pack-size maths, GST included vs excluded, CGST+SGST, multiple findings on one line, unmatched drug, unsupported region, India default with no signals.

### Phase 5: Evaluation (Checkpoint 5)
22. `eval/claims_labelled.jsonl`: ~50 claims (Indian scheme forwards, health myths, economic statistics, historical), each `{text, expected_label, official_source_url}`. Hold out 10.
23. `eval/run.py`:
    - accuracy overall and per label (non-CANNOT_VERIFY), CANNOT_VERIFY rate
    - **% of verdicts with a verified quote (target 100%)**
    - LLM calls, tokens and $ per claim; p50/p95 latency
    - writes `eval/report.md`
24. `eval/bills/`: the expected `ChargeFinding` statuses and amounts for B's sample bills, checked by the runner.
25. Tune `config/scorer.json` on the non-held-out set and report the held-out numbers honestly.

## Acceptance criteria
- [ ] Scorer and charge-check unit tests pass offline (≥ 25 + ≥ 20).
- [ ] **Every non-CANNOT_VERIFY verdict cites ≥ 1 T1/T1b source with `quote_verified=true`.**
- [ ] CTX sources never change a label (test).
- [ ] A fabricated LLM quote is caught (test).
- [ ] On-demand `verify_claims`, uncached: p50 ≤ 15 s, ≤ 4 LLM calls. Cached: under 300 ms, 0 LLM calls.
- [ ] A 25-claim scan: ≤ 40 LLM calls total.
- [ ] Eval: accuracy on non-CANNOT_VERIFY answers ≥ 75%; known fake forwards are **never TRUE**. Report the actual numbers honestly.
- [ ] Bills: the ceiling, above-MRP and wrong-GST cases are flagged with correct ₹ amounts and official refs (`source_url` + `as_of`); an unknown drug → CANNOT_VERIFY.
- [ ] Region behaviour matches D-008 (tests).
- [ ] A retriever being down → still a result (possibly CANNOT_VERIFY), never an exception.
- [ ] VerifyStack deploys to `dev-c` and `demo`; ARNs are in SSM; secrets are in Secrets Manager; IAM is least-privilege.

## Risks
- **Official-only evidence** means more CANNOT_VERIFY. That's intended (D-004), so invest in good official-domain coverage and snippet extraction.
- **API keys** (Fact Check, web search): get them on day 1.
- **Rate limits** (PubMed, Wikipedia, search provider): rely on the caches and back off.
- **Stale data:** always display `as_of`, and confirm the GST rates and NPPA prices for the demo drugs by hand.

## Definition of done
- VerifyStack is live in `demo` from `main`
- stubs can be switched off
- `eval/report.md` is committed with the real numbers
- the thresholds are tuned in config
- the demo bills and forwards produce the expected verdicts
