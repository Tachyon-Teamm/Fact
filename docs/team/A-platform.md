# Brief A: Platform & Experience (App, APIs, Orchestration, AWS Hosting)

> ⚠️ **Superseded for the hackathon:** use [../tasks/README.md](../tasks/README.md) and your file in `docs/tasks/`. This v3 brief stays for after the hackathon.

> Prerequisites: [PRODUCT.md](../PRODUCT.md), [ARCHITECTURE.md](../ARCHITECTURE.md) §3–§6, §9–§13, §17, [DECISIONS.md](../DECISIONS.md), [00-overview.md](00-overview.md).

## Mission
You own everything the user touches and everything that connects the pieces:
- the **Expo app** (one codebase for web and Android)
- auth, the APIs, routing, the Step Functions orchestration
- the result cards, next steps, complaint drafts, share links and the savings ledger
- **the AWS hosting and deployment of the whole system**

You also own the shared contracts and fixtures, and you are the integrator who runs the demo.

## In scope
- **App:** the Expo (React Native) + TypeScript + Expo Router app, deployed to the web via **AWS Amplify Hosting** and to Android as an APK
- **Auth:** **Cognito** + Amplify JS v6
- **APIs:** **CloudFront → API Gateway** REST + WebSocket, and their Lambdas
- **Logic:** Router, Notify, Composer, the **Step Functions** `ScanDocument` definition (B and C provide the task Lambdas)
- **Actions** (`backend/actions/`): next-step rendering, complaint drafts, share links, ledger
- **Shared code:** `backend/common/*` (models, config, aws, bedrock wrapper, cost tracker, errors, logging), `tests/fixtures/`, `tests/integration/`
- **Config:** `config/limits.json`, `models.json`, `next_steps.json`, `authorities.json`
- **Infra:** the CDK app + `DataStack` + `PlatformStack`, AWS account setup, CI/CD, Budgets, the CloudWatch dashboard

## Out of scope
- Reading inputs, filtering and search: that's B.
- Claims, evidence, scoring, price rules and choosing next-step codes: that's C.

Consume their functions; don't reimplement them.

## Owned paths
`frontend/`, `infra/app.py`, `infra/stacks/data_stack.py`, `infra/stacks/platform_stack.py`, `backend/common/`, `backend/api/`, `backend/router/`, `backend/notify/`, `backend/compose/`, `backend/actions/`, `prompts/router.md`, `prompts/compose.md`, `config/{limits,models,next_steps,authorities}.json`, `tests/fixtures/`, `tests/integration/`, `.github/`

## Your AWS hosting & deployment responsibilities
You are the **AWS owner** for the account and for the platform layer:
1. **Account setup (day 1):**
   - IAM Identity Center users for A, B and C (a PowerUser-style permission set plus `iam:PassRole` scoped to `fc-*` roles)
   - region `us-east-1`
   - **enable Bedrock model access** (the cheap text model candidates + Titan Text Embeddings v2)
   - AWS Budgets alarms at 50/80/100% of the agreed monthly cap
2. **CDK app skeleton** (`infra/app.py`): the `-c env=` context, naming `fc-{env}-…`, tags `project=factcheck`, `env`, `owner`. Stack order: Data → Ingest/Verify → Platform. SSM parameter helpers for cross-stack wiring.
3. **DataStack:**
   - the S3 data bucket (SSE, Block Public Access, lifecycle rules per §10.2)
   - the S3 Vectors bucket
   - platform DynamoDB tables (Sessions, Messages, Documents, Jobs, Connections, Usage, Shares, Ledger)
   - all names published to SSM
4. **PlatformStack:**
   - Cognito user pool + app client (no secret, for mobile and web)
   - API Gateway REST (Cognito authorizer) and WebSocket (Lambda authorizer that verifies the JWT)
   - **CloudFront** in front of the REST API (forwards `CloudFront-Viewer-Country`; caches `/s/*`; optional WAF rate rule)
   - Router/Notify/Composer/Actions Lambdas
   - the Step Functions state machine (it reads B's and C's Lambda ARNs from SSM)
   - the CloudWatch dashboard + alarms; X-Ray
5. **Web hosting:**
   - an **AWS Amplify Hosting** app connected to the GitHub repo, build `cd frontend && npm ci && npx expo export --platform web`, artifact dir `frontend/dist`
   - SPA rewrite rule (all paths → `/index.html`)
   - env vars for the API URL, WebSocket URL and Cognito IDs (from CDK outputs)
   - `main` → production URL; PR previews on
6. **Android build:**
   - `eas build -p android --profile preview` (or `npx expo run:android` + Gradle locally) produces an APK
   - upload the APK to S3 `releases/` and share it via a presigned link for the demo
   - `app.json`: package id `com.factchecker.app` (placeholder; confirm with the team), camera and photo permissions
7. **CI/CD (GitHub Actions + OIDC):**
   - an IAM role `fc-github-deploy` trusting GitHub OIDC for this repo's `main` branch
   - `ci.yml` on PRs: ruff, pytest, `cdk synth`, TS typecheck/lint, `expo export` smoke test
   - `deploy.yml` on `main`: `cdk deploy --all -c env=demo`; Amplify builds the frontend on its own

## Interfaces
**You provide:**
- `backend/common/models.py` (ARCHITECTURE §9): **your first deliverable**, frozen at Checkpoint 1.
- `bedrock.py`:
  - `converse_json(prompt_id, system, messages, schema, model_key) -> dict`: temperature 0, tool-schema JSON output, prompt caching, retries with backoff, token accounting, `BudgetExceeded` past the cap
  - `embed(texts) -> list[list[float]]` (Titan v2, batched)
- `cost.py`:
  - `JobCost` context manager, `record_llm`, `record_transcribe`, `estimate_usd()`
  - prices come from `config/models.json`
- `config.py`, `aws.py`, `errors.py`, `logging.py`
- `compose(results, intent)`, `render_next_step(next_step)`, `draft_complaint(finding)`
- Type generation: `make types` (pydantic → JSON Schema → `frontend/src/api/types.gen.ts`)

**You consume:**
- B: `ingest`, `parse_bill`, `funnel`, `index_chunks`, `search_segments`
- C: `extract_claims`, `verify_claims`, `check_charges`

Use their `stub.py` until the real ones land.

## Tasks (in order)

### Phase 1: Foundations (Checkpoint 1; everyone is blocked on you, so go fast)
1. Repo scaffold per overview §4:
   - `pyproject.toml` (ruff, black, pytest), pre-commit
   - `AGENTS.md`/`CLAUDE.md` already exist; keep them updated
   - `.github/CODEOWNERS` with real GitHub usernames
2. `models.py` exactly per §9, with enums. Review it with B and C, then freeze it.
3. Fixtures for every model in `tests/fixtures/`, plus the `inputs/` folder.
4. `config/*.json` skeletons with the defaults from §10.4 and §11.
5. The `common/` modules (above).
6. AWS account setup + CDK skeleton + DataStack; empty Ingest/Verify stacks for B and C to fill. Deploy `dev-a` and help B and C deploy `dev-b`/`dev-c`.
7. **Expo app shell:**
   - `npx create-expo-app frontend -t` (TypeScript, Expo Router); add `react-native-web`, `aws-amplify`, `@aws-amplify/react-native`, `expo-image-picker`, `expo-document-picker`, `expo-secure-store`, `@react-native-async-storage/async-storage`, `expo-sharing`, `expo-clipboard`, `expo-image-manipulator`
   - `src/theme.ts`
   - **It must run on the web and an Android emulator before this checkpoint is done.**

### Phase 2: API, auth, chat (Checkpoint 2)
8. Sign-in screens (Amplify Auth: email + password, sign-up, confirm code). Tokens are sent as `Authorization: Bearer`.
9. REST handlers per §6.1: sessions, messages, uploads (presigned POST with conditions), check.
10. WebSocket `$connect` / `$disconnect` / `send_event`. Client: auto-reconnect; **fall back to polling `GET /messages` every 3 s**.
11. **Router** per §6.2: rules first, LLM fallback; ≥ 30 unit-test messages including forwards, questions, "draft complaint" and small talk.
12. **On-demand path:**
    1. `CHECK_CLAIM` → `search_segments` (if the session has docs)
    2. → `extract_claims` → `verify_claims` → `compose`

    Return a 202 + WebSocket push if it's close to the API Gateway 29 s limit.
13. **Composer:**
    - templates insert verdicts, numbers, quotes, dates and URLs; the LLM writes only connective text
    - **a post-check rejects any number or URL not present in the input**
    - the "nothing false among N, M unchecked" message; the medical disclaimer
14. **ClaimCard component:**
    - 5-verdict badge, claim text, timestamp link, confidence bar
    - official quote + date + domain
    - collapsible "Other fact-checkers say (not used for verdict)"
    - next step line

    Works at 360 px width.

### Phase 3: Scan orchestration (Checkpoints 3–4)
15. The **SearchBox** accepts:
    - a pasted link (YouTube detection) or pasted text
    - a photo: `expo-image-picker` (camera on Android, file picker on web), compressed to ≤ 2000 px
    - a PDF or audio file: `expo-document-picker`
16. `source_key` + idempotency (§4.1): reuse finished Documents, subscribe to running Jobs.
17. **The Step Functions definition**, exactly per §5:
    - Choice on `kind`, including `text`
    - the short-text shortcut
    - Parallel (IndexChunks | funnel → ExtractClaims → Map(VerifyClaim, MaxConcurrency 5))
    - retries; catch per Map item → `CANNOT_VERIFY` with reason ERROR
    - a 45 min timeout
    - `.waitForTaskToken` for Transcribe (B owns the EventBridge → `SendTaskSuccess` Lambda)
18. **Notify:** fan out progress to every subscribed session's connections, and persist the stage in Jobs.
19. **Screens:**
    - per-job ProgressBar
    - **BillCard** (per-line chip, official reference with as-of, GST check, overcharge ₹, alternative)
    - **UncheckedPanel** with Check buttons
    - timestamp links open YouTube (`expo-linking` on Android)
    - **cost badge**

### Phase 4: SHOULD/COULD features (Checkpoint 5)
20. `render_next_step` from `config/next_steps.json`. **Complaint drafts:**
    - `config/authorities.json` + Markdown templates, filled from `ChargeFinding`/`Verdict`; no patient PII
    - Copy / Share buttons (`expo-clipboard`, `expo-sharing`)
    - **Every portal URL in the config must be checked by a human before the demo**
21. **Share links:**
    - `POST /results/{id}/share` → a PII-free snapshot in S3 + a `Shares` row
    - the public route `GET /s/{token}` + the app screen `app/s/[token].tsx`
    - the pharmacy name is hidden unless opted in
22. **Ledger (COULD):** write rows for OVERCHARGED findings; `/me/ledger`; a "found vs recovered" widget; mark recovered.
23. **Usage limits** (§11) in the Router, with a friendly 429 message.
24. Demo script `docs/demo.md`: pre-warm the demo videos, forwards and bills in `demo`; build and distribute the APK; run the failure drills from §14.

## Acceptance criteria
- [ ] Contracts, fixtures, stubs and config are merged; all three dev envs deploy; the Expo shell runs on the web **and** Android (Checkpoint 1).
- [ ] Sign up and sign in work on the web and Android with the same Cognito pool.
- [ ] Type a claim → a ClaimCard with ≥ 1 official, quoted, dated citation in under 20 s.
- [ ] Paste a captioned YouTube link → live progress stages → scan cards + unchecked count + cost badge. The same link in a new session returns instantly (no new execution).
- [ ] Paste a known fake forward → FALSE or CANNOT_VERIFY, never TRUE.
- [ ] Take a bill photo with the Android camera → BillCard; the same bill uploaded on the web gives an identical result.
- [ ] Clicking Check on an unchecked statement → a verdict with a timestamp link.
- [ ] Composer: there's a test proving it never outputs a number or URL absent from its input.
- [ ] A Map item failure doesn't fail the job; a Transcribe failure gives a friendly "upload audio instead" message.
- [ ] Share link opens on the web without login and contains no PII; the complaint draft is filled correctly.
- [ ] `demo` deploys from `main` via GitHub Actions; Amplify serves the web app; the APK is available via S3.
- [ ] Budgets alarms are set and the dashboard shows cost per job.

## Risks
- **Bedrock access** may take time, so request it first.
- **API Gateway's 29 s limit:** use 202 + WebSocket.
- **WebSocket auth:** no native Cognito authorizer, so use a Lambda authorizer.
- **Expo + Amplify v6 on Android:** follow the Amplify React Native setup (`@aws-amplify/react-native`, `react-native-get-random-values` polyfill). Test early.
- **Step Functions 256 KB payload limit:** pass IDs and S3 keys only.

## Definition of done
- the `demo` env is live on AWS from `main`
- the web app is on Amplify and the Android APK is built from the same commit
- the demo script runs end to end twice in a row
- the dashboard shows the cost per job
