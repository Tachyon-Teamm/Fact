# Team Overview: How Three People (and Their Agents) Build This Without Colliding

> ⚠️ **Superseded for the hackathon:** use [../tasks/README.md](../tasks/README.md) and your file in `docs/tasks/`. This v3 brief stays for after the hackathon.

> **Read order for humans and agents:**
> 1. [../PRODUCT.md](../PRODUCT.md): what & why
> 2. [../ARCHITECTURE.md](../ARCHITECTURE.md): how
> 3. [../DECISIONS.md](../DECISIONS.md): what's decided
> 4. this file
> 5. **your own brief**: [A: Platform](A-platform.md) · [B: Ingestion & Funnel](B-ingestion-funnel.md) · [C: Verification & Pricing](C-verification-pricing.md)
>
> Section references like "§8.5" point into ARCHITECTURE.md.

## 1. The product in 5 lines
- An "Is this true?" engine. Input: a bill photo, a forwarded message, a YouTube link or a file.
- Output: cards with **TRUE / FALSE / MISLEADING / OVERCHARGED / CANNOT_VERIFY** (bill lines that pass = FAIR). Each card has a **quoted, dated official source** and a **next step**. Then the user can chat to ask about any statement.
- India first.
- **Everything hosted on AWS.**
- The front end is **one Expo (React Native) codebase for the web and Android**.

## 2. Rules everyone must follow (agents included)
1. **The LLM never decides a verdict.** It extracts and labels only; code checks quotes; the scorer decides. Prices are pure arithmetic (D-002).
2. **Only official primary sources count toward verdicts.** Fact-checkers, Wikipedia and news are context only (D-004).
3. **Quote + date + link on every verdict, and a next step on every result** (D-007).
4. **Cost caps** come from `config/limits.json`. Never send a whole transcript to an LLM; never transcribe twice (D-005).
5. **No PII:** redact bills before storing or sending to a model; never log bill text.
6. **Nothing is hard-coded:** thresholds, prices, tax rates, model IDs and URLs live in `config/` or `reference/` data with `as_of` dates.
7. **Front end:** React Native primitives only; no DOM or CSS; it must run on web and Android (D-017).
8. **Stay in your lane:** edit only the folders you own (§3). For a change elsewhere, open an issue or PR and tag the owner.

## 3. Ownership map (CODEOWNERS enforces it)
| Path | Owner | Notes |
|---|---|---|
| `frontend/` (Expo app: web + Android) | **A** | |
| `infra/app.py`, `infra/stacks/data_stack.py`, `infra/stacks/platform_stack.py` | **A** | |
| `infra/stacks/ingest_stack.py` | **B** | |
| `infra/stacks/verify_stack.py` | **C** | |
| `backend/common/` | **A** | `models.py` is **shared**: changes need A+B+C approval |
| `backend/api/`, `backend/router/`, `backend/notify/`, `backend/compose/`, `backend/actions/` (next steps, complaints, share, ledger) | **A** | |
| `backend/ingest/`, `backend/funnel/`, `backend/search/`, `data/loaders/` | **B** | |
| `backend/verify/`, `backend/price/`, `eval/`, `prompts/` | **C** | |
| `config/limits.json`, `models.json`, `next_steps.json`, `authorities.json` | **A** | C chooses the model IDs; A edits the file |
| `config/checkworthy.json` | **B** | |
| `config/source_weights.json`, `scorer.json`, `price.json` | **C** | |
| `tests/fixtures/` | **A** | shared; each owner reviews their models' fixtures |
| `tests/unit/<area>/` | each owner | |
| `tests/integration/` | **A** | |
| `docs/` | everyone; `PRODUCT.md`, `DECISIONS.md` and `ARCHITECTURE.md` §9 need team agreement | |
| `.github/` | **A** | |

## 4. Repo layout
```
AGENTS.md  CLAUDE.md  README.md  .gitignore  pyproject.toml
.github/            CODEOWNERS, pull_request_template.md, workflows/ (ci.yml, deploy.yml)        — A
infra/              CDK (Python): app.py + stacks/{data,platform,ingest,verify}_stack.py      — A/B/C per file
backend/
  common/           models.py, config.py, aws.py, bedrock.py, cost.py, errors.py, logging.py  — A
  api/ router/ notify/ compose/ actions/                                                      — A
  ingest/  funnel/  search/                                                                   — B
  verify/  price/                                                                             — C
data/loaders/       nppa.py, mrp_dataset.py, jan_aushadhi.py, gst_rates.py                    — B
prompts/            claim_extract.md, stance.md, drug_normalize.md, router.md(A), compose.md(A)
config/             *.json (owners per §3)
eval/               claims_labelled.jsonl, bills/, run.py, report.md                          — C
frontend/           Expo app (web + Android)                                                  — A
  app/              Expo Router screens
  src/api/          typed client + types.gen.ts (generated)
  src/components/   ClaimCard, BillCard, SearchBox, ProgressBar, UncheckedPanel, …
  src/theme.ts
tests/
  fixtures/         one JSON per contract model + inputs/ (sample bills, video IDs, forwards)
  unit/<area>/  integration/
docs/
```

## 5. Shared contracts: the seams between us
- Defined in `backend/common/models.py` (pydantic v2), copied from ARCHITECTURE §9. **Frozen at Checkpoint 1.**
- TypeScript types for the app are generated from them (`make types` → `frontend/src/api/types.gen.ts`).

| Provider | Function | Consumer |
|---|---|---|
| B | `ingest(document) -> Document` | A (state machine) |
| B | `parse_bill(doc_id) -> (BillMeta, list[BillLineItem])` | A → C |
| B | `funnel(doc_id) -> (top, unchecked)` | A → C |
| B | `index_chunks(doc_id) -> int` | A |
| B | `search_segments(session_id, query, k=5) -> list[Segment]` | A |
| C | `extract_claims(candidates=None, text=None, segments=None) -> list[Claim]` | A |
| C | `verify_claims(claims) -> list[Verdict]` | A |
| C | `check_charges(meta, lines, viewer_country) -> list[ChargeFinding]` | A |
| C | `normalize_drug_name(raw) -> NormalizedDrug` | B (loaders) |
| A | `compose`, `render_next_step`, `draft_complaint` | A |

**Changing a contract:** open a PR titled `contract: …` touching only `models.py` + fixtures, with all three approving, then regenerate the TS types. Never change a contract inside a feature PR.

## 6. Working in parallel: stubs & fixtures
- `tests/fixtures/<Model>.json` holds realistic samples for every model. A writes them on day 1; B and C check theirs.
- Every provider ships `backend/<area>/stub.py` with the real signatures, returning fixtures. Switch between stubs and real code with the env var `USE_STUBS=true|false`.
- **Shared golden inputs** in `tests/fixtures/inputs/`:
  - `yt_short.txt` (~5 min captioned video ID) and `yt_hearing.txt` (~3–4 h captioned hearing)
  - `forwards/*.txt` (≥ 5 known fake forwards and 2 true ones)
  - `bills/bill_over_ceiling.jpg`, `bill_above_mrp.jpg`, `bill_wrong_gst.jpg`, `bill_fair.jpg`, `bill_unknown_drug.jpg` (PII removed or synthetic)
  - `eval/claims_labelled.jsonl` (C)

## 7. AWS: one account, no collisions (D-013, D-015, D-016)
- **Region:** `us-east-1` for everything.
- **Account:** one shared account. A creates an **IAM Identity Center** user for each teammate.
  - Sign in with `aws sso login --profile factcheck`; never create long-lived access keys.
- **Your personal environment:** `dev-a`, `dev-b` or `dev-c`. Deploy with `cdk deploy --all -c env=dev-<you>`. Every resource name starts with `fc-<env>-`.
  - You deploy the *whole* app into your env (with other people's areas switchable to stubs), so you can test end to end without touching anyone else.
- **Shared `demo` environment:** deployed **only** by GitHub Actions from `main`. Never deploy `demo` by hand.
- **Cross-stack wiring** goes through SSM parameters `/fc/<env>/…`, not CloudFormation exports. Your stack publishes what others need (e.g. B publishes its Lambda ARNs).
- **Bedrock model access** must be enabled once per account (A, day 1).
- **Cost safety:**
  - AWS Budgets alarms
  - tear down your dev env when you're done for the day with `cdk destroy` (S3 Vectors and DynamoDB on-demand are cheap, but tidy up)
  - never raise limits in `config/limits.json` without telling the team

## 8. Conventions
- **Python 3.12:**
  - `ruff` + `black`, type hints on public functions, `pytest`
  - AWS clients only via `backend/common/aws.py`; Bedrock only via `backend/common/bedrock.py` (counts tokens and enforces caps)
  - config only via `backend/common/config.py`
  - errors: `UserFacingError(code, message)` for anything the user sees
  - logs: structured JSON with `job_id`, `doc_id`, `stage`; never bill text
- **TypeScript (Expo):**
  - strict mode, ESLint + Prettier
  - React Native primitives only; Expo modules for device features
  - one API client; no `window`/`document`/CSS outside `*.web.tsx`
- **Git:**
  - `main` is protected; branches `a/<topic>`, `b/<topic>`, `c/<topic>`
  - small PRs with at least one reviewer from another stream; CI green before merge
  - Conventional-commit style messages (`feat(funnel): …`, `fix(scorer): …`, `contract: …`)
- **Prompts:** versioned Markdown files in `prompts/`, all temperature 0 with JSON output; any change needs an eval run (C).

## 9. Integration checkpoints
| # | Name | Done when | Who |
|---|---|---|---|
| 1 | **Foundations** | Contracts, fixtures, stubs, config skeleton, CDK skeleton deploys to all 3 dev envs, Bedrock access on, Expo app shell runs on web **and** an Android emulator | A leads, all |
| 2 | **On-demand check** | Type a claim → real `verify_claims` → ClaimCard with an official quote (web + Android) | A + C |
| 3 | **Video & text scan** | YouTube link or pasted forward → progress → scan cards + unchecked panel + cost badge | A + B + C |
| 4 | **Bill check** | Bill photo (camera on Android, upload on web) → BillCard with correct OVERCHARGED/FAIR/CANNOT_VERIFY lines | A + B + C |
| 5 | **SHOULD + demo-ready** | Jan Aushadhi alternative, complaint draft, share link; caches; demo data pre-warmed; failure drills pass; `demo` env deployed from `main`; Android APK built | all |

The critical path is Checkpoint 1. After it, B and C build fully in parallel against stubs.

## 10. When you or your agent are unsure
1. Is it answered in PRODUCT / ARCHITECTURE / DECISIONS / your brief? Then follow it.
2. Does it only affect your folders? Then decide, and note it in your PR description.
3. Does it affect a contract, another person's folder, the product's behaviour, or cost? **Stop and ask the team.** Record the outcome as a new row in DECISIONS.md.

## 11. Open decisions
See the bottom of [../DECISIONS.md](../DECISIONS.md).
