# BUILD-3H.md: The 3-Hour Build (v4)

> **Goal:** a judge uses it directly, with their own inputs, and loves it. The core path must be flawless:
> **chat → drop or paste anything → claims → official-source search → verified quotes → verdict from code → "How we checked".**
> The engine spec is [ENGINE.md](ENGINE.md). Decisions D-018 to D-031 are in [DECISIONS.md](DECISIONS.md).

## 1. The rule: build everything the judge touches; skip what they never see (D-018)
The goal tonight: **a judge opens the link on a laptop or phone, drops in their own forward, screenshot, link or bill, and loves what comes back.** With three people each running parallel agent lanes, coding is not the bottleneck. These things are, and agents can't speed them up:
- Bedrock model access approval
- API keys (Exa, Google Fact Check)
- the first AWS deploy
- building the official corpus
- live latency

So we cut by one test only: **does the judge feel it?**

| Judge feels it → BUILD tonight | Judge never sees it, or it gets in the way → SKIP tonight |
|---|---|
| Chat UI (ChatGPT/Perplexity style), drag and drop, mobile | Step Functions, WebSocket (polling looks identical to the judge) |
| Any input: text, screenshot, PDF, any URL, YouTube with timestamps | 4 CDK stacks, 3 dev envs, CI/OIDC (one stack, one env) |
| Verdicts with verified official quotes, deep links, "How we checked" | **Cognito login: a login wall in front of a judge is a loss** |
| **Bill check → OVERCHARGED ₹X** (the biggest wow) | Transcribe and audio uploads (slow; captions cover YouTube) |
| **Share link** (the judge sends the result to a phone) | Savings ledger (needs history; nothing to show in a demo) |
| **Complaint draft** (one tap, from a template) | S3 Vectors (an in-memory index is faster at this size) |
| Jan Aushadhi cheaper alternative (if the data is loaded) | Android APK build (Expo Go on a phone shows the same app) |
| Speed: answer under 20 s, with live steps while waiting | |

**The real risk is coverage, not features.** Judges will type their *own* claims, not our pre-warmed ones. So these get the most effort:
- breadth of the Official Corpus
- live Exa search over official domains
- a friendly CANNOT VERIFY that shows what we searched

### Agent lanes (each person runs 2–3 agents in parallel git worktrees)
| Person | Lane 1 | Lane 2 | Lane 3 |
|---|---|---|---|
| A | Chat UI + cards + trace | API (FastAPI on Lambda) + jobs + uploads + deploy | Share page + complaint draft + polish on phone |
| B | Official Corpus crawl + index | Ingest (text/image/PDF/URL/YouTube) | Bill parsing (Textract `AnalyzeExpense`) + NPPA / Jan Aushadhi data |
| C | Retrieval + rerank + stance + quote check | Scorer + eval set + tests | Bill rules (ceiling/MRP/GST) + next steps |

Use `superpowers:dispatching-parallel-agents` / `using-git-worktrees`. Each lane owns its folders (overview §3), so no two agents edit the same file.

## 2. Exact stack (all AWS, `us-east-1`; D-032 replaces Expo for tonight)
| Layer | Choice |
|---|---|
| Frontend | **Vite + React 18 + TypeScript (strict) + Tailwind CSS + shadcn/ui**, `react-markdown`, `lucide-react` icons. Responsive (360 px phone → desktop), installable PWA. Hosted on **Amplify Hosting** (`npm run build` → `dist/`) |
| API | **Python 3.12 + FastAPI**, on **Lambda** via **Mangum**, exposed by a **Lambda Function URL** (CORS on). Async jobs: the Lambda invokes itself (`InvocationType=Event`). The app polls `GET /jobs/{id}` every 1 s |
| Jobs | **DynamoDB** `fc-dev-Jobs` (on-demand, TTL 7 days). Local dev: an in-memory dict |
| Files | **S3** `fc-dev-data-<account>`: `uploads/`, `evidence/` snapshots, `shares/` |
| LLM | **Bedrock**: the cheapest available Claude Haiku model for claims + stance (temperature 0, JSON). Exact model ID in `config/models.json` |
| Embeddings | **Bedrock Titan Text Embeddings V2** (`amazon.titan-embed-text-v2:0`, 512 dims, normalized) |
| Rerank | **Bedrock Cohere Rerank 3.5** (`cohere.rerank-v3-5:0`) |
| OCR | **Textract**: `DetectDocumentText` (screenshots), `AnalyzeExpense` (bills) |
| Corpus search | `rank-bm25` + NumPy cosine, fused by RRF; files `data/corpus/passages.jsonl` + `vectors.npy` committed and bundled into the Lambda |
| Web search | **Exa** (`includeDomains` = allowlist, `contents.text`); **Tavily** fallback |
| Context | **Google Fact Check Tools API** (never scored) |
| Input readers | `trafilatura` (URLs), `pypdf` (PDFs), `youtube-transcript-api` (captions) |
| Matching | `rapidfuzz` (quotes, spans, drug names) |
| Infra | **AWS CDK (Python)**, one stack `infra/app.py`, one env `dev`. Secrets (Exa, Fact Check keys) in **Secrets Manager** |
| Tests | `pytest` (backend), Vitest (frontend), Playwright via the `webapp-testing` skill for the real page |

## 3. Shared contract (freeze at 0:20; `backend/common/models.py`)
```python
CheckRequest(text: str | None, url: str | None, upload_key: str | None, client_id: str)
Job(job_id, status: "queued"|"running"|"done"|"error", steps: list[Step], result: CheckResult | None)
Step(name: "reading"|"finding_claims"|"searching"|"ranking"|"checking_quotes"|"scoring", detail: str, done: bool)
Claim(claim_id, text, span, claim_type, entities: list[str])
Passage(passage_id, url, domain, title, publisher, tier, published_at, fetched_at, text, page, char_start, char_end, snapshot_key, origin: "corpus"|"web")
StanceLabel(passage_id, stance, confidence, quote, quote_verified: bool, grounding: float | None)
Citation(n, url, deep_link, domain, publisher, quote, published_at, stance, tier, snapshot_key)
Trace(queries: list[str], searched: dict[str, int], kept: list[dict], rejected: list[dict], scores: dict)
Verdict(claim: Claim, label: "TRUE"|"FALSE"|"MISLEADING"|"CANNOT_VERIFY", confidence: float,
        citations: list[Citation], context_sources: list[Citation], reason_codes: list[str],
        next_step: NextStep, trace: Trace)
CheckResult(input_kind, verdicts: list[Verdict], charges: list[ChargeFinding], cost: dict)
# Bills: BillMeta, BillLineItem, OfficialRef, ChargeFinding, NextStep exactly as ARCHITECTURE §9
```
API:
- `POST /check` → `{job_id}`
- `GET /jobs/{job_id}` → `Job`
- `POST /uploads` → presigned POST
- `POST /share {job_id}` → `{share_url}`; `GET /s/{token}` → a read-only result (PII-free)
- `POST /complaint {job_id, line_no}` → `{draft_md, authority, portal_url}` (from a template)

## 4. Who does what

> **Executable plans with tests, files and interfaces: [tasks/README.md](tasks/README.md) → [A](tasks/A.md) · [B](tasks/B.md) · [C](tasks/C.md). If anything below differs, the task files win.**

### A: App + API shell + deploy
1. **0:00–0:20:**
   - write `models.py` + fixtures (`tests/fixtures/*.json`) + `stub` mode (`USE_STUBS=true` returns a fixture `Job`)
   - push it, so B and C can start
2. **0:20–1:30:** the chat UI (D-025), built from React Native primitives:
   - **thread layout:** the user message on the right; the answer cards inline below it
   - **composer:** text box + attach button (`expo-document-picker` / `expo-image-picker`, which work on web and Android) + **drag and drop on web** in `Composer.web.tsx`
   - **live steps** while polling ("Searching 3 official sources… Checking quotes…")
   - **VerdictCard:**
     - badge, "You said" / "We checked"
     - evidence map line ("3 official refute · 0 support")
     - numbered citations with deep links and "archived copy"
     - next step
     - a collapsible **"How we checked"** trace
   - **sources panel:** all citations for the answer, Perplexity-style
3. **1:30–2:00:** FastAPI app, job table, self-invoke, uploads, one CDK stack; deploy to `dev`.
4. **2:00–3:00:** integration with B and C, demo polish, and pre-warming the demo inputs.

### B: Input + Official Corpus
1. **0:00–1:00:** build the Official Corpus (the most important asset):
   - crawl about 300–1,000 pages:
     - PIB Fact Check + PIB releases on schemes
     - WHO fact sheets and myth-busters
     - MoHFW advisories
     - NPPA ceiling list
     - MyScheme pages
     - RBI/SEBI investor alerts
   - store records with `sha256`, `fetched_at`, `published_at`
   - chunk them, then build `data/corpus/passages.jsonl` + `vectors.npy` (Titan vectors; BM25 built at load)
2. **1:00–1:45:** `backend/ingest/`: text, image (Textract), PDF (`pypdf`), any URL (`trafilatura`), YouTube captions; checkworthiness rules (ARCHITECTURE §7.4) for long input.
3. **1:45–2:15:** `search_corpus(query, k=30)` with hybrid RRF fusion (ENGINE §4.2).
4. **2:15–3:00:** demo inputs: 5 fake forwards (screenshots + text), 2 true ones, 1 short YouTube video with captions.

### C: Engine
1. **0:00–0:45:**
   - `scorer.py` + 20 unit tests (offline)
   - `eval/claims.jsonl` with 20 labelled claims (ENGINE §10)
2. **0:45–1:45:** `extract_claims` (span check), queries, the Exa retriever (allowlisted, full text, snapshot to S3), the Fact Check API (context), Cohere rerank (top 8, at most 2 per domain).
3. **1:45–2:30:** stance batch + quote verification + the Guardrails cross-check (if time) + templates + the trace.
4. **2:30–3:00:** run `eval/run.py`, tune `min_rerank` and the thresholds, and **confirm "TRUE on a known-false claim" = 0**.

## 5. Checkpoints (stop and integrate at each one)
| Time | Done when |
|---|---|
| 0:20 | `models.py` + fixtures on `main`; the UI renders a fixture verdict |
| 1:30 | Typing a claim in the UI → real engine → a verdict with at least one verified official quote |
| 2:15 | Pasting a forward, dropping a screenshot and pasting a YouTube link all work end to end |
| 2:15b | Bill photo → OVERCHARGED/FAIR lines with the NPPA quote; share link + complaint draft work |
| 2:45 | Eval run shows 0 false TRUEs; demo stories pre-warmed; 10 unseen claims tried by a teammate playing judge |
| 3:00 | Deployed URL works on a laptop and on an Android phone (Expo Go) |

## 6. Demo stories (pre-warm all three)
1. **Fake scheme forward (screenshot):** FALSE, with a PIB Fact Check quote that opens at the sentence. The trace shows the 4 queries and 2 rejected non-official pages.
2. **Health myth (pasted text):** FALSE, with a WHO quote. Context: "2 fact-checkers agree".
3. **Opinion ("Brand X is the best"):** CANNOT VERIFY, "here's everything we searched". This proves we don't guess.
4. **A pharmacy bill photo:** one line OVERCHARGED by ₹X with the NPPA quote → one tap for a complaint draft → share the link to a phone.
5. **Hand it over:** the judge types their own claim. That's the real test, so practise it with unseen claims at 2:45.
