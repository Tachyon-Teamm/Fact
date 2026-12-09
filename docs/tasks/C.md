# C: Fact-Check Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Also use `claude-api` (prompting, JSON output) and `deepeval:deepeval` (eval) where noted.

**Goal:** Replace the stub `run_check` in `backend/pipeline/api.py` with the real engine: claims → queries → corpus + web search → rerank → stance + quote checks → scorer → template answer + trace, and the bill price rules.

**Architecture:** Every step is a small module in `backend/verify/` or `backend/price/` with offline unit tests. `run_check` wires them together and calls B's frozen functions (`read_input`, `search_corpus`, `parse_bill`), which return sample data until B lands, so C never waits.

**Tech Stack:** Python 3.12, boto3 (Bedrock: Claude Haiku, Cohere Rerank 3.5, optional Guardrails), exa-py, httpx, rapidfuzz.

**Spec:** [../ENGINE.md](../ENGINE.md) §1–§10 · contract: `backend/common/models.py` · thresholds: `config/engine.json`, `config/scorer.json`, `config/source_weights.json`

## Global Constraints
- Edit only C paths. Dependencies go in `requirements/c.txt`. Read thresholds through `backend.common.config.load(...)`; never hard-code them.
- **The LLM never writes answer text** (D-020). Labels only: TRUE/FALSE/MISLEADING/CANNOT_VERIFY; OVERCHARGED/FAIR/CANNOT_VERIFY.
- Every verdict except CANNOT_VERIFY has ≥ 1 citation with a **verified** quote. Every result has `next_step` and `trace`.
- Bedrock: temperature 0, JSON output, model IDs from `config/models.json` (A owns the file; send A the IDs you choose).
- `run_check` never raises for one bad claim. That claim becomes CANNOT_VERIFY with reason `ERROR`.

## Review Focus
1. **A claim with only fact-checker (CTX) evidence** must be CANNOT_VERIFY, never TRUE/FALSE. Test in C1.
2. **An LLM quote that is a paraphrase** must fail the quote check. Test in C2: a paraphrase scoring below 92 gets `quote_verified=False`.
3. **The LLM returns invalid JSON or times out** → retry once, then CANNOT_VERIFY with `ERROR`. Test in C5 with a mocked bad response.
4. **The same domain returns 5 strong passages** → at most 2 are kept. Test in C4.
5. **A bill line whose drug isn't in the reference data** → `UNMATCHED` → CANNOT_VERIFY, never FAIR. Test in C6.

---

### Task C1: Scorer (offline; start immediately)
**Files:** Create `backend/verify/scorer.py`, `tests/verify/test_scorer.py`

**Interfaces:** Produces `score(labels: list[tuple[StanceLabel, Passage]], claim_type: str, now: datetime) -> tuple[ClaimLabel, float, list[str], dict]` (label, confidence, reason_codes, scores `{S_sup,S_ref,W,net}`). The formula is ENGINE §7 exactly, with constants from `config/scorer.json`.

- [ ] **Step 1: Failing tests (≥ 12):**
  - 1 T1 REFUTES high, verified → FALSE
  - 1 T1 SUPPORTS high, verified → TRUE
  - 1 T1 SUPPORTS low → CANNOT_VERIFY (W = 0.3 < 0.8)
  - Review Focus 1: CTX-only REFUTES high → CANNOT_VERIFY
  - `quote_verified=False` is ignored
  - T1 SUPPORTS high + T1 REFUTES high → MISLEADING `OFFICIAL_SOURCES_DISAGREE`
  - a statistic source 4 years old → weight × 0.25
  - historical → no decay
  - undated → × 0.8
  - confidence = `round(min(1, W/3)·|net|, 2)`
- [ ] **Step 2: Run** `pytest tests/verify/test_scorer.py -v` (FAIL) → **Step 3: implement** → **Step 4: run** (PASS)
- [ ] **Step 5: Commit** `feat(verify): deterministic scorer`

### Task C2: Quote check, span check, deep links (offline)
**Files:** Create `backend/verify/textcheck.py`, `tests/verify/test_textcheck.py`

**Interfaces:**
- `normalize(s) -> str`: NFKC, unify quotes and dashes, collapse whitespace, lowercase
- `verify_quote(quote, passage_text) -> tuple[bool, int, int]`: verified, char_start, char_end. Exact substring after normalizing, else rapidfuzz `partial_ratio ≥ config.engine.quote_match_min`
- `verify_span(span, input_text) -> bool`: `span_match_min`
- `deep_link(url, quote, page=None) -> str`: `url#:~:text=<first 8 words URL-encoded>`; PDFs get `#page=N`

- [ ] Tests:
  - exact quote → True, with offsets
  - curly vs straight quotes → True
  - Review Focus 2: a paraphrase → False
  - `deep_link` encodes spaces as `%20`; a PDF gets `#page=3`
- [ ] Implement → PASS → commit `feat(verify): quote/span checks and deep links`

### Task C3: Web retrieval + context (needs the Exa and Fact Check keys)
**Files:** Create `backend/verify/web.py`, `backend/verify/factcheck.py`, `backend/verify/tiers.py`, `tests/verify/test_web.py`

**Interfaces:**
- `tier_for(url) -> Tier | None` from `config/source_weights.json`. Write your own; don't import B's.
- `search_web(queries: list[str]) -> tuple[list[Passage], list[dict]]`: passages with `origin="web"` plus rejected items `{url, reason}`. Uses Exa `includeDomains`=T1+T1b with `contents.text`, chunked into about 250 words, and snapshots each page to `evidence/{sha256}.txt` (S3 when `BUCKET` is set, otherwise `.cache/evidence/`).
- `search_factchecks(claim_text) -> list[Citation]`: Google Fact Check `claims:search`, tier CTX.

- [ ] Tests (mocked HTTP):
  - a non-allowlisted URL lands in rejected with `not_allowlisted`
  - Exa results become passages with `fetched_at` and `snapshot_key`
  - a Fact Check response maps to CTX citations
- [ ] Implement → PASS → commit `feat(verify): allowlisted web search, snapshots, fact-check context`

### Task C4: Rerank (needs Bedrock)
**Files:** Create `backend/verify/rerank.py`, `tests/verify/test_rerank.py`

**Interfaces:** `rerank(claim: str, passages: list[Passage]) -> tuple[list[Passage], list[dict]]`. Uses Bedrock `cohere.rerank-v3-5:0`. Keeps the top `rerank_keep` with at most `max_per_domain` per domain and drops passages below `min_rerank` (reason `low_relevance`). Dedupes by `passage_id` (reason `duplicate`).

- [ ] Tests (the reranker client injected as a fake):
  - Review Focus 4: the per-domain cap
  - the threshold drop
  - duplicates removed
- [ ] Implement → PASS → commit `feat(verify): Cohere rerank with domain cap`

### Task C5: Claims + stance via the LLM (needs Bedrock)
**Files:** Create `prompts/claim_extract.md`, `prompts/stance.md`, `backend/verify/llm.py`, `backend/verify/claims.py`, `backend/verify/stance.py`, `tests/verify/test_llm_steps.py`

**Interfaces:**
- `extract_claims(inp: InputText) -> list[Claim]`:
  - inputs over 20 sentences are first cut to the top 20 by the checkworthiness rules (ARCHITECTURE §7.4; your own copy)
  - one LLM call returns ≤ `max_claims` claims, each with a `span`
  - claims whose span fails `verify_span` are dropped
  - a short user question is used directly as one claim
- `make_queries(claim) -> list[str]`: templates + 1 LLM call for 2 more; ≤ `max_queries_per_claim`
- `label_stance(claim, passages) -> list[StanceLabel]`:
  - one batched call
  - each quote is checked with `verify_quote`; a failure sets `NOT_ENOUGH_INFO`, `quote_verified=False`
  - optional Guardrails grounding cross-check when `cross_check=true` (ENGINE §6.3)

- [ ] Tests (a mocked Bedrock client):
  - a span not in the input → the claim is dropped
  - a stance quote not in the passage → `NOT_ENOUGH_INFO`
  - Review Focus 3: invalid JSON → one retry, then an error marker
- [ ] Implement (use the `claude-api` skill for prompt and JSON-schema patterns; temperature 0) → PASS → commit `feat(verify): claim extraction and stance labelling`

### Task C6: Bill price rules (offline, against B's reference files)
**Files:** Create `backend/price/match.py`, `backend/price/rules.py`, `tests/price/test_rules.py`

**Interfaces:**
- `check_charges(meta: BillMeta, lines: list[BillLineItem], viewer_country: str | None) -> list[ChargeFinding]`
- Uses ARCHITECTURE §8.7 exactly: normalize → rapidfuzz match (≥ 88 match, else UNMATCHED) → region (D-008) → per-unit maths → OVER_CEILING (> ceiling × 1.02) / ABOVE_MRP / WRONG_GST (tolerance 0.5 pp) / FAIR → next-step code → Jan Aushadhi alternative
- Reads `data/reference/india/*.json`

- [ ] Tests (temporary reference JSON in the test):
  - over ceiling → OVERCHARGED with the right `overcharge_amount`
  - fair → FAIR
  - Review Focus 5: unknown drug → CANNOT_VERIFY
  - a US bill → `UNSUPPORTED_REGION`
- [ ] Implement → PASS → commit `feat(price): ceiling/MRP/GST rules`

### Task C7: Wire `run_check` + answer templates + trace
**Files:**
- Create: `backend/verify/compose.py`, `backend/pipeline/engine.py`, `tests/pipeline/test_run_check.py`
- Modify: `backend/pipeline/api.py` (body only)

**Interfaces:** `run_check(req, report)`:
1. `read_input`, then report `reading`
2. if `is_bill`: `parse_bill` → `check_charges`, report `pricing`
3. else: `extract_claims`, report `finding_claims`
4. per claim, in a thread pool of 5: `make_queries` → `search_corpus` + `search_web` + `search_factchecks` (report `searching`) → `rerank` (`ranking`) → `label_stance` (`checking_quotes`) → `score` (`scoring`)
5. `compose`: citations numbered 1..n, `deep_link`, `next_step` code chosen per ARCHITECTURE §8.8 with `text` from `config/next_steps.json`, and the full `Trace`
6. `cost` counts

- [ ] Tests (every dependency mocked):
  - a FALSE path produces citations, a trace and `DONT_SHARE_REPORT`
  - one claim raising → that claim is CANNOT_VERIFY `ERROR` and the others still finish
  - `tests/contract` still passes
- [ ] Implement → PASS → commit `feat(pipeline): real run_check`

### Task C8: Eval gate
**Files:** Create `eval/claims.jsonl`, `eval/run.py`
- [ ] 20 labelled claims (ENGINE §10): 8 PIB-debunked forwards, 5 WHO myths, 4 true official facts, 3 opinions.
- [ ] `python eval/run.py` prints the accuracy, the CANNOT_VERIFY rate, **false TRUE count (must be 0)** and the average seconds per claim. Optionally report to DeepEval (`deepeval:deepeval`).
- [ ] Tune `min_rerank` and the scorer thresholds in config until false TRUE = 0. Commit `feat(eval): labelled set and gate`.
