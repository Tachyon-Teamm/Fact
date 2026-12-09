# A: App, API and Deploy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. UI work also uses `ui-ux-pro-max` (system choices), `frontend-design:frontend-design` (implementation), `shadcn-ui`, then `webapp-testing` / the Playwright MCP to check the real page.

**Goal:** The chat app a judge uses directly (ChatGPT/Perplexity style), the FastAPI job API around C's `run_check`, share + complaint, and one deployed AWS environment.

**Architecture:**
- A Vite React SPA polls a FastAPI app. The app runs `run_check` (C's frozen function) in the background and stores `Job` objects.
- The UI is built from `tests/fixtures/*.json` first (`VITE_USE_FIXTURES=1`), so it never waits for the backend.
- One CDK stack: Lambda (FastAPI + Mangum, Function URL), DynamoDB `Jobs`, S3 bucket, Amplify Hosting.

**Tech Stack:** Vite + React 18 + TypeScript strict + Tailwind + shadcn/ui + react-markdown + lucide-react; Python 3.12 FastAPI + Mangum; AWS CDK (Python).

**Spec:** [../BUILD-3H.md](../BUILD-3H.md) §2–§3, [../ENGINE.md](../ENGINE.md) §8 · contract: `backend/common/models.py` · samples: `tests/fixtures/*.json`

## Global Constraints
- Edit only A paths. Python deps go in `requirements/a.txt`; JS deps in `frontend/package.json`.
- **No login** (D-025). An anonymous `client_id` (UUID in `localStorage`) is sent with each check; rate limit `per_ip_checks_per_hour` from `config/limits.json`.
- **The UI shows only what the backend sends.** Never generate or rewrite verdict text, quotes or next steps in the frontend.
- It must work at **360 px** (phone) and on desktop. Upload types and the size cap come from `config/limits.json`.
- `frontend/src/api/types.ts` mirrors `backend/common/models.py` by hand (field names identical).

## UI decisions (made; build exactly this)
- **Layout:**
  - desktop: a left sidebar with past checks (from `localStorage`); a centre thread at max width 760 px; a right **Sources panel** with all citations of the selected answer
  - phone: one column; the sidebar becomes a drawer; the Sources panel becomes a bottom sheet
- **Empty state:**
  - title "Is this true?"
  - subtitle "Drop a forward, screenshot, link, video or pharmacy bill. We check it against official sources only."
  - 4 example chips that fill the composer: a fake ₹5000 scheme forward, a health myth, a YouTube link, "Check a pharmacy bill"
- **Composer:**
  - pinned at the bottom: a multiline textarea, a paperclip (file picker), a send button
  - **drag and drop anywhere on the page**, with an overlay reading "Drop to check"
  - pasting an image from the clipboard works
  - attached files show a thumbnail chip with a remove ×
- **Thread:** the user message on the right (text, link preview or image thumbnail). The answer on the left:
  1. **Live steps** while the job runs (from `Job.steps`): a checklist with a spinner on the current step
  2. Per claim, a **VerdictCard**:
     - a coloured verdict badge (FALSE red, TRUE green, MISLEADING amber, CANNOT VERIFY grey) + confidence
     - "You said" (span, quoted) / "We checked" (claim)
     - the **evidence map** line ("3 official sources refute · 0 support · 2 fact-checkers agree")
     - numbered citation chips `[1] [2]` that highlight the source in the Sources panel
     - the next-step box
     - a collapsible **"How we checked"** (queries, searched counts, kept/rejected table with reasons, scores)
  3. Per bill, a **BillCard** table: medicine, billed per unit, official reference (source + as-of), status chip (OVERCHARGED red, FAIR green, CANNOT VERIFY grey), overcharge ₹, cheaper alternative, **[Draft complaint]**
  4. Footer actions: **Share**, Copy, "Ask about this…" (prefills the composer)
- **Citation:** publisher + domain favicon, the date, the quote in a left-bordered blockquote, "Open at quote ↗" (`deep_link`), "Archived copy".
- **Tone:** a calm, trustworthy, editorial look; one accent colour; no gradients or emoji; system font or Inter. Run `hallmark`'s sloplint report before the demo.

## Review Focus
1. **A job that errors or takes over 60 s**: show `Job.error` or "Still checking…" with a Retry button, never an endless spinner. Test with `job_error.json` and a polling timeout.
2. **A 25 MB file or a .docx dropped**: reject it at once with the allowed types and limit. Test in Composer.
3. **A very long claim or quote** (500+ chars) must wrap and never break the layout at 360 px. Playwright screenshot at 360 px.
4. **A verdict with 0 citations** (CANNOT_VERIFY): the card shows "What we searched" from the trace instead of an empty sources area. Test with a fixture.
5. **Polling after a tab sleep**: resume and fetch the final state; no duplicate messages. Test by advancing fake timers.

---

### Task A1: App shell + fixture mode (start immediately)
**Files:**
- Create: `frontend/` (Vite React TS template; Tailwind; shadcn init: button, card, badge, sheet, collapsible, tooltip, scroll-area, textarea)
- Create: `frontend/src/api/types.ts`, `frontend/src/api/client.ts`

**Interfaces:**
- `createCheck(body: CheckRequest) => Promise<{job_id: string}>`
- `getJob(id: string) => Promise<Job>`
- `getUploadUrl(file: File) => Promise<{upload_key: string, url: string, fields: Record<string,string>}>`
- with `VITE_USE_FIXTURES=1`, these return `tests/fixtures/*.json`, with steps revealed over about 3 s

- [ ] Vitest: `getJob` in fixture mode eventually returns `status: "done"`, and `result.verdicts[0].label === "FALSE"`
- [ ] Commit `feat(app): shell, types, fixture-mode client`

### Task A2: Chat UI (all components above)
**Files:** `frontend/src/components/{Composer,DropOverlay,Thread,UserMessage,StepList,VerdictCard,EvidenceMap,CitationChip,SourcesPanel,TracePanel,BillCard,EmptyState,Sidebar}.tsx`, `frontend/src/App.tsx`
- [ ] Vitest + Testing Library:
  - the VerdictCard renders the badge, span, claim, `[1]` and the next step from `job_done_claims.json`
  - the BillCard renders the status chips from `job_done_bill.json`
  - Review Focus 2, 4
- [ ] Playwright (`webapp-testing`) screenshots at 360 px and 1280 px of: empty state, running, claims answer, bill answer. Check Review Focus 3. Open the screenshots yourself.
- [ ] Commit `feat(app): chat thread, verdict and bill cards, sources panel, trace`

### Task A3: API
**Files:**
- Create: `backend/api/app.py`, `backend/api/jobs.py`, `backend/api/handler.py`, `tests/api/test_api.py`

**Interfaces:**
- `POST /check` (CheckRequest) → `{job_id}`
- `GET /jobs/{id}` → `Job`
- `POST /uploads {filename, content_type, size}` → presigned POST
- `POST /share {job_id}` → `{share_url}`
- `GET /s/{token}` → `Job` (PII-free: drop `bill_meta.pharmacy_name`)
- `POST /complaint {job_id, line_no}` → `{draft_md, authority, portal_url}`, filled from a template with the finding's values

**How it runs:**
- **Job store:** `JobStore` protocol with `MemoryJobStore` (local) and `DynamoJobStore` (`JOBS_TABLE` env).
- **Running jobs:** locally, a background thread calls `run_check(req, report)`. Each `report(step)` appends to `Job.steps` and saves. On Lambda, `handler.py` self-invokes with `InvocationType=Event`.

- [ ] pytest with the stubbed `run_check`:
  - `POST /check` then poll → `done` with a valid `CheckResult`
  - an exception in `run_check` → `status=error` with a friendly `error`
  - over the rate limit → 429
  - the share snapshot has no pharmacy name
- [ ] Run locally: `uvicorn backend.api.app:app --reload`. Point the UI at it (`VITE_API_URL`). End to end with stubs.
- [ ] Commit `feat(api): jobs, uploads, share, complaint`

### Task A4: Deploy (Minute 0 first: Bedrock access, AWS access for B and C; see README)
**Files:** Create `infra/app.py`, `infra/requirements.txt`, `amplify.yml`, `config/models.json` (model IDs C chooses)

**Resources in the stack:**
- S3 bucket (Block Public Access, 7-day lifecycle on `uploads/`)
- DynamoDB `fc-dev-Jobs` (TTL)
- Lambda (Python 3.12, arm64, 1,024 MB, 5 min timeout, bundling `backend/`, `config/`, `data/corpus/`, `data/reference/` + `requirements.txt`), with Function URL + CORS
- IAM: `bedrock:InvokeModel`, `bedrock:Rerank`, `textract:*Expense*` / `DetectDocumentText`, S3 and DynamoDB on its own resources, self-invoke, and Secrets Manager read for the Exa and Fact Check keys
- Amplify app from the repo (`frontend/`, `npm run build`, `dist/`) with `VITE_API_URL`

- [ ] `cdk deploy -c env=dev` → curl `POST /check` on the Function URL returns a `job_id`. Open the Amplify URL on a phone.
- [ ] Commit `feat(infra): single-stack deploy`

### Task A5: Integration + demo polish (from 2:00)
- [ ] Pull often. Each time B or C pushes a real body, redeploy and run the 3 demo stories (BUILD-3H §6).
- [ ] Pre-warm the demo inputs (run each once so the result is cached).
- [ ] The judge path: open the URL on a phone → drop a screenshot → a verdict in under 20 s → tap `[1]` → the source opens at the quote → Share.
- [ ] Commit `chore(app): demo polish`
