# Fact Checker: Architecture (v3)

> ⚠️ **For the hackathon build, [ENGINE.md](ENGINE.md) and [BUILD-3H.md](BUILD-3H.md) override this file where they conflict (D-031).** Superseded here: §4–§5 orchestration (polling instead of Step Functions/WebSocket), §6.1 inputs (D-022) and auth (D-025), §6.3 LLM connective text (D-020), §6.4 layout (D-025), §8.2 retrieval (D-021, D-026, D-027), §8.4 stance checks (D-029). This file remains the post-hackathon target.

> **Read [PRODUCT.md](PRODUCT.md) first** (what & why). This document is the *how*. Decisions referenced as D-xxx live in [DECISIONS.md](DECISIONS.md). Team ownership lives in [team/](team/).
> Owners: **A** = Platform & Experience, **B** = Ingestion & Cost Funnel, **C** = Verification & Pricing.

---

## 0. Summary
**A search-style "Is this true?" engine with chat follow-up, hosted entirely on AWS.** One Expo (React Native) codebase serves both the **website** and an **Android app** (D-017).

The user submits any of:
- a **photo or PDF** (a pharmacy bill or another document)
- **pasted text** (a forwarded message)
- a **YouTube link**
- an **audio/video file**

The system:
1. **Reads the input** (captions/Transcribe, Textract, plain text).
2. **Shrinks it cheaply** (rule-based cost funnel, no LLM).
3. **Extracts claims or bill lines.**
4. **Checks each one against official primary sources.**
5. **Decides with our own code:** a scorer for claims, arithmetic for prices.
6. **Returns verdict cards** (TRUE / FALSE / MISLEADING / OVERCHARGED / CANNOT_VERIFY, plus FAIR for bill lines), each with a quoted, dated source and a next step.

The user can then ask about any statement, share results, draft complaints, and track overcharges.

**Non-negotiables (PRODUCT §7):**
- the LLM never decides (D-002)
- official primary sources only (D-004)
- quote + date for every verdict
- a next step on every result (D-007)
- capped cost (D-005)
- PII redaction
- no Indian prices for other regions (D-008)

## 1. Goals / non-goals / anti-goals
- **Goals (v1 MUST):**
  - video, long-video, text and bill checks
  - on-demand "is this statement true?"
  - verdict cards with official evidence
  - next steps
  - capped cost per job
  - live progress
  - all hosted on AWS
- **v1 SHOULD:** Jan Aushadhi alternatives, complaint drafts, share links. **COULD:** savings tracker, Hindi.
- **Non-goals (v1):**
  - visual-only claims in video frames
  - live streams
  - non-India price data
  - insurance (designed for in PRODUCT §10, not built)
  - checking every sentence of long videos up front
- **Anti-goals:** see PRODUCT §14.

## 2. Approach (decided, D-002)
| | Approach | Status |
|---|---|---|
| ✅ | LLM extracts claims and labels evidence stance → code verifies quotes → **our scorer** decides from stance × official-source weight × recency; prices = pure code | **Chosen** |
| ✗ | A Bedrock Agent decides everything | Rejected (that's a wrapper) |
| ⏭ | A fine-tuned verifier on SageMaker | Later: replaces only the stance labeler (§8.4) |

## 3. System overview

```
                         ┌───────────────────────────── A: Platform ─────────────────────────────┐
 Expo app: Web (Amplify  │ CloudFront ─► API Gateway REST ─► Router ─► Step Functions "ScanDocument" │
 Hosting) + Android      │ API Gateway WebSocket ◄── Notify ◄── (progress events)                    │
   Cognito sign-in    ◄──┤ Composer · NextStep renderer · Complaint drafts · Share pages · Ledger    │
                         └──────────────┬──────────────────────────────────────────┬────────────────┘
                                        │                                          │
      ┌──────────── B: Ingestion & Funnel ─────────────┐   ┌──────────── C: Verification & Pricing ───────────┐
      │ YouTube captions → yt-dlp → Transcribe         │   │ claim extraction (Bedrock, cheap model)           │
      │ Textract (AnalyzeExpense / DetectDocumentText) │   │ retrievers: OFFICIAL sources (+ context leads)    │
      │ pasted text → segments                         │   │ stance labeler + quote verification (code)        │
      │ PII redaction · parse_bill                     │──►│ VERDICT SCORER (pure Python)                      │
      │ segment → checkworthy → dedupe → rank          │   │ drug match · region · ceiling/MRP/GST compare     │
      │ chunk + embed → S3 Vectors · search_segments   │   │ next-step codes · authority selection             │
      │ loaders: NPPA, MRP, Jan Aushadhi, GST rates    │   │ claim/evidence caches · eval                      │
      └────────────────────────────────────────────────┘   └───────────────────────────────────────────────────┘
 Storage: S3 · S3 Vectors · DynamoDB · Secrets Manager · SSM Parameter Store      Region: us-east-1 (D-013)
```

**AWS services:**
- **Front end & auth:** Amplify Hosting, Cognito.
- **APIs & orchestration:** CloudFront, API Gateway (REST + WebSocket), Lambda (Python 3.12; container images via ECR where heavy), Step Functions, EventBridge (+ Scheduler).
- **Storage & config:** S3, S3 Vectors, DynamoDB, Secrets Manager, SSM Parameter Store.
- **AI & reading:** Textract, Transcribe, Bedrock (cheap text model + Titan Text Embeddings v2).
- **Operations:** CloudWatch + X-Ray, AWS Budgets, IAM Identity Center.
- **Infrastructure:** CDK (Python).

Details in §17.

## 4. End-to-end flows

### 4.1 New submission (scan)
1. The UI uploads files via a presigned S3 POST (`POST /sessions/{id}/uploads`). YouTube links and pasted text need no upload.
2. `POST /sessions/{id}/messages {text, attachments}`.
3. The Router creates a `Document` per attachment, plus one for pasted text if it looks like a forward (§6.2), and computes its `source_key`:
   - `yt:<videoId>`
   - `sha256:<file hash>`
   - `txt:<sha256 of normalized text>`
4. **Idempotency:** a finished Document with the same `source_key` → reuse its results (0 cost). A running one → subscribe this session to that Job.
5. Otherwise start **ScanDocument** (§5). Progress → Notify → WebSocket. At the end, the Composer posts `message.final` with cards.

### 4.2 On-demand check ("is this true?")
1. Router → `CHECK_CLAIM`.
2. If the session has Documents → B's `search_segments(session_id, question, k=5)` locates where it was said (timestamp or page).
3. C's `extract_claims(text=…, segments=…)` → one atomic `Claim`. If it was not found in the source: "I couldn't find this in the video; checking the claim itself."
4. C's `verify_claims([claim])` → `Verdict` → Composer → reply. Target under 20 s. Fall back to 202 + WebSocket if close to the API Gateway 29 s limit.

### 4.3 Follow-up ("why?", "sources?", "draft complaint", "share")
- Answered from stored results; no new retrieval unless a new claim is detected.
- "Draft complaint" → A's complaint builder (§6.6).
- "Share" → share link (§6.7).

### 4.4 Bill
Textract AnalyzeExpense → B's `parse_bill` (redacted) → C's `check_charges` (ceiling, MRP, GST per line, alternative, next step) → BillCard → ledger update if OVERCHARGED (§6.8).

## 5. Orchestration: Step Functions "ScanDocument" (A owns the definition; B and C own the task Lambdas)

```
ResolveSource ─┬─ youtube ─► FetchCaptions ─ found? ─yes────────────────────────────────┐
               │                   └─no─► DownloadAudio ─► SplitIfOver3h ─►              │
               │                          StartTranscribe (.waitForTaskToken; EventBridge │
               │                          completion) ─► NormalizeTranscript ────────────┤
               ├─ audio/video file ─► (same path as DownloadAudio, source = S3) ──────────┤
               ├─ text ─► TextToSegments ─────────────────────────────────────────────────┤
               └─ image/pdf ─► TextractAnalyze ─► ClassifyDoc ─┬─ bill ─► ParseBill ─► CheckPrices ─► Compose
                                                               └─ text ─► ToSegments ────┤
                                                                                         ▼
          Parallel[ IndexChunks | Checkworthiness ─► Dedupe ─► Rank(topN) ─► ExtractClaims ─► Map(VerifyClaim, MaxConcurrency=5) ]
                                                                                         ▼
                                                                         Compose ─► Notify(final)
```
- **Short-text shortcut:** if the text has 15 segments or fewer (a typical forward), skip ranking and send all checkworthy segments to ExtractClaims.
- **Retries:** Bedrock throttling/5xx → exponential backoff ×4; external sources → ×2.
- **Failure isolation:** a Map item that fails gives that claim `CANNOT_VERIFY` with reason `ERROR`; the job continues. A Transcribe failure ends the job with a friendly error ("upload the audio file instead").
- **Timeouts:** job 45 min; Lambda 5 min; DownloadAudio is a container Lambda with 15 min and 6 GB ephemeral storage (switch to Fargate if needed).
- **Transcribe limit:** a batch job accepts at most 4 h of audio, so `SplitIfOver3h` cuts parts of ≤ 3 h and offsets their timestamps when merging.
- **Payloads:** state carries IDs and S3 keys only (Step Functions limit 256 KB).

## 6. Platform (A)

### 6.1 REST API (CloudFront → API Gateway; Cognito JWT authorizer except public share routes)
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/sessions` | — | `{session_id}` |
| GET | `/sessions` | — | sessions |
| GET | `/sessions/{id}/messages` | — | messages (WebSocket polling fallback) |
| POST | `/sessions/{id}/uploads` | `{filename, content_type, size}` | `{upload_id, url, fields}` |
| POST | `/sessions/{id}/messages` | `{text, attachments:[{type:"youtube",url}\|{type:"file",upload_id}], client_msg_id}` | `{message_id, job_ids}` (202 if async) |
| POST | `/sessions/{id}/check` | `{text, doc_id?}` | `{message_id}` |
| POST | `/results/{message_id}/complaint` | `{finding_ref}` | `{draft_md, authority, portal_url}` (SHOULD) |
| POST | `/results/{message_id}/share` | `{show_pharmacy?: bool}` | `{share_url}` (SHOULD) |
| GET | `/s/{share_token}` | — | public read-only snapshot (no auth) |
| GET | `/me/ledger` | — | overcharge totals and items (COULD) |
| POST | `/me/ledger/{item_id}/recovered` | — | mark recovered (COULD) |

**Uploads:**
- Content types: `image/jpeg`, `image/png`, `application/pdf`, `audio/*`, `video/mp4`.
- Limits: 20 MB for images/PDFs, 500 MB for audio/video.
- **Pasted text** limit: 20,000 chars.

CloudFront in front of the API adds the `CloudFront-Viewer-Country` header, which the Router passes to C as `viewer_country`.

**WebSocket** (`wss://…?token=<jwt>`, Lambda authorizer verifies the Cognito JWT):
- `job.progress {job_id, doc_id, stage, pct, detail}`. Stages: `fetching | transcribing | reading_document | filtering | verifying | pricing | composing`.
- `message.final {message_id, session_id, content_md, cards}`
- `job.error {job_id, code, user_message}`

### 6.2 Router
- Intents: `NEW_SUBMISSION`, `CHECK_CLAIM`, `FOLLOW_UP`, `ACTION` (complaint/share), `SMALL_TALK`. **Rules first:**
  - attachment present → `NEW_SUBMISSION`
  - pasted text longer than 200 chars or containing forward markers ("Forwarded", "*Share this*", links) → `NEW_SUBMISSION` (kind `text`)
  - "true / false / fake / real / correct / did he say / is it" or a quoted statement → `CHECK_CLAIM`
  - "complaint / report / share" → `ACTION`
  - "why / sources / explain" → `FOLLOW_UP`
- A cheap LLM is used only when the rules conflict or match nothing (JSON schema, temperature 0).
- Enforces per-user limits (§11) before starting jobs.

### 6.3 Composer
- Input: structured results only (`ScanResult`, `Verdict[]`, `ChargeFinding[]`). Output: `content_md` + `cards`.
- Verdict words, numbers, quotes, dates and URLs are inserted **by code** into templates. An LLM may write only the connective sentences, and the output is checked: every number or URL in it must exist in the input.
- Empty scan: "No false claims among N checked; M statements not checked; ask me about any of them."
- Health topics append "This is not medical advice; consult a doctor."

### 6.4 Front end: one codebase for Web + Android (D-017)
**Stack:**
- **Expo (React Native) + TypeScript + Expo Router**, with `react-native-web` for the browser.
- **Web build:** `npx expo export --platform web` gives a static site hosted on **AWS Amplify Hosting**.
- **Android build:** the same code built to an APK/AAB with `eas build -p android` (or `npx expo run:android` locally). iOS comes for free later.

**Portability rules (enforced in review):**
1. **UI:** only React Native primitives (`View`, `Text`, `Pressable`, `FlatList`, `Image`, `TextInput`). No HTML tags or DOM APIs (`window`, `document`, `localStorage`) outside `*.web.tsx` platform files.
2. **Styling:** `StyleSheet` plus a shared `theme.ts` (colors, spacing, type). No CSS files, and no web-only UI libraries (MUI, shadcn, etc.).
3. **Device features through Expo modules only:**
   - `expo-image-picker` (camera + gallery), `expo-document-picker` (PDF/audio), `expo-sharing`, `expo-clipboard`
   - `expo-secure-store` (native) / `@react-native-async-storage/async-storage` for storage
   - `expo-linking` for deep links
4. **Auth:** **AWS Amplify JS v6** (`aws-amplify` + `@aws-amplify/react-native`) against Cognito. Tokens go as `Authorization: Bearer` headers, **never cookies**, so the same API serves web and Android.
5. **Networking:** `fetch` + native `WebSocket` only (both exist on web and Android). One typed API client in `frontend/src/api/`.
6. **Uploads:** presigned S3 POST via `FormData` with a file `uri`, which works on both platforms. Images are resized/compressed on device (`expo-image-manipulator`, max 2000 px) to cut upload time and Textract cost.
7. **Types:** TypeScript types are **generated** from the pydantic contracts (`backend/common/models.py` → JSON Schema → `frontend/src/api/types.gen.ts`). Never hand-edit them.
8. **Layout:** responsive with flexbox and `useWindowDimensions`. Every screen must work at 360 px wide (phone) and on desktop.
9. **No server-side rendering**; the app is a pure static client.

**Android-ready extras (designed now, built when porting):**
- **"Share to Fact Checker":** an Android share-sheet target, so users can share a WhatsApp forward, a YouTube link or a photo straight into the app (`expo-share-intent` or a config plugin). This is the main Android entry point.
- App Links for share URLs (`/s/{token}` opens in the app).

**Screens (Expo Router):**
- `app/(auth)/sign-in.tsx`
- `app/index.tsx`: search/home
- `app/session/[id].tsx`: results + chat
- `app/s/[token].tsx`: public share
- `app/ledger.tsx`

**Contents:**
- **Search box** (hero) accepting drag-and-drop photo/PDF/audio, a pasted link, or pasted text. **Result page** of cards with a chat box below. Session history in a sidebar.
- **ClaimCard:**
  - verdict badge (5 verdicts), claim text, timestamp or page link (`youtube.com/watch?v=…&t=…s`), confidence bar
  - quoted official source with date and domain
  - collapsible "Other fact-checkers say" (context sources; marked as not used for the verdict)
  - next step line
- **BillCard:** per line — medicine, qty, billed per unit, official reference (type, source, as-of), GST check, status chip, overcharge amount, Jan Aushadhi alternative, and [Draft complaint].
- **Unchecked statements panel** with a **Check** button.
- **Cost badge** per job ("this check cost $0.04").
- **Share** button; **ledger** widget ("₹146 overcharges found · ₹40 recovered").

### 6.5 Next-step rendering
C returns `next_step = {code, params}` (§9). A owns `config/next_steps.json`, mapping each code to its wording and link. Example codes:

| Code | Meaning |
|---|---|
| `REFUND_THEN_NPPA` | ask for a refund, then complain to NPPA |
| `REFUND_THEN_LEGAL_METROLOGY` | ask for a refund, then complain to Legal Metrology |
| `GST_DISPUTE` | dispute the GST charged |
| `DONT_SHARE_REPORT` | don't share the forward; report it |
| `NO_ACTION` | nothing to do |
| `CONSULT_DOCTOR` | see a doctor |
| `CHECK_OFFICIAL_PORTAL` | check the official portal |
| `CANNOT_VERIFY_TIPS` | what to try when we can't verify |

### 6.6 Complaint drafts (SHOULD)
- `config/authorities.json` (A owns the wording; C's rules choose the code).
- The draft is a Markdown template filled with the finding: item, date, pharmacy and city, the official rule quoted with its date, the amount, and the request.
- No patient PII. Shown with copy/download.
- The portal URLs in the config must be confirmed before the demo (PRODUCT §9.2).

### 6.7 Share links (SHOULD)
- A share writes an immutable, PII-free snapshot JSON to S3 (`shares/{token}.json`) and a `Shares` row.
- `token` = 128-bit random, base64url.
- The public page renders it without auth. The pharmacy name is hidden unless `show_pharmacy`. It shows "checked on <date>".

### 6.8 Savings ledger (COULD)
- The Composer writes `Ledger` rows for each OVERCHARGED line: `amount`, `status=found`. The user can mark one `recovered`. The `/me/ledger` totals feed the widget.

### 6.9 Infrastructure: see §17.

## 7. Ingestion & cost funnel (B)

### 7.1 YouTube
1. Parse the ID from watch, youtu.be, shorts or embed URLs (accept a `t=` parameter). Reject playlists and live streams.
2. Read metadata; reject if longer than 6 h.
3. **Captions first** (`youtube-transcript-api`): manual en, then auto en, then translated to en.
4. **Fallback:** `yt-dlp` audio-only → S3 `audio/{source_key}/` → Transcribe (`en-US`/`en-IN`, speaker labels, max 10).
5. **Risk:** YouTube often blocks AWS IPs. Mitigations: an optional proxy (Secrets Manager), "upload the audio instead", and pre-warmed demo videos.

### 7.2 Documents & text
- **Bills:** Textract `AnalyzeExpense` (sync for images; async `StartExpenseAnalysis` for multi-page PDFs).
- **Other documents:** `DetectDocumentText` (async for PDFs).
- **Pasted text:**
  - normalize: strip forward headers and emojis, keep URLs as metadata
  - split into sentences; each becomes a `Segment` with `page=None, start_s=None`
- **ClassifyDoc:** a bill if it has ≥ 2 `LineItem`s **and** (a pharmacy keyword, a GSTIN, a drug-licence no., or ≥ 1 line fuzzy-matching the drug list). Otherwise a text document.
- **PII redaction (before storing or calling any model):**
  - remove patient/doctor names, phone, email and patient address (Textract `SummaryFields` types + regex)
  - **keep** pharmacy name, GSTIN, city, pincode

### 7.3 Segmentation
- spaCy `en_core_web_sm` sentences. Raw auto-captions with no punctuation: split on pauses over 1.5 s or 30 words.
- `Segment` keeps `start_s/end_s/speaker` (transcripts) or `page` (documents).

### 7.4 Checkworthiness filter (CPU, no LLM): the main cost lever
Additive score per sentence; keep if score ≥ 3. Weights live in `config/checkworthy.json`.

| Feature | Points |
|---|---|
| number / percent / currency / year | +2 |
| named entity (ORG, GPE, PERSON, LAW, NORP) | +1 each (max +3) |
| statistic/causal cue ("increased", "doubled", "causes", "cures", "rate", "percent", "scheme", "free") | +2 |
| comparative/superlative ("more than", "highest", "never", "always", "100%") | +1 |
| attribution ("according to", "studies show", "government announced") | +1 |
| question | −3 |
| opinion/hedge ("I think", "I believe", "in my view") | −2 |
| fewer than 6 tokens | −3 |
| procedural ("I yield", "the chair recognizes", "without objection", "thank you") | −3 |

### 7.5 Dedupe & rank
- Titan embeddings v2 (batched); greedy clusters at cosine ≥ 0.90. Keep the top member, with `occurrences`.
- **Rank** = score + 0.5·log(occurrences).
- **Diversity cap:** at most 5 per 30-min window.
- The top `MAX_SCAN_CLAIMS` (25) go to `top`; the rest go to `unchecked`.

### 7.6 Index & search
- **Chunks:** 60 s windows with 15 s overlap (documents/text: ~200 tokens), embedded with Titan.
- Stored in the S3 Vectors index `transcript-chunks`, keyed by `source_key` (never re-embedded), with metadata `{source_key, doc_id, start_s, end_s, page, text}`.
- `search_segments` filters by the session's `source_key`s.

### 7.7 Official reference data (India)
Each loader writes `s3://…/reference/india/*.json` with `as_of` and `source_url` on every record. Key format: `generic|strength|form` (normalizer owned by C).

| File | Contents |
|---|---|
| `nppa_ceiling.json` | ceiling price per unit (excl. GST) for scheduled formulations under DPCO 2013, with notification ref |
| `mrp_brands.json` + `mrp_median.json` | brand-level MRP per unit from a public dataset (licence checked); median per key |
| `jan_aushadhi.json` | PMBJP product list with unit price |
| `gst_rates.json` | official GST rate per HSN / medicine category from the current CBIC notification (rates changed in Sep 2025; confirm current figures) |

A monthly EventBridge Scheduler job re-runs the loaders.

## 8. Verification & pricing (C)

### 8.1 Claim extraction (cheap Bedrock model, temperature 0, JSON schema)
- Input: candidates with ±1 sentence of context and the speaker.
- Output: atomic, **decontextualized** claims (pronouns resolved, time explicit) with `claim_type ∈ {statistic, scientific, health, scheme, financial, historical, event, quote, other}`, `entities` and `checkable`.
- 10 candidates per call; prompt caching on the system prompt.

### 8.2 Evidence retrieval (official first, D-004)
- **Query generation:** templates (entities + numbers + claim type) first; the LLM only if they return 0 results.
- **Retrievers** (common interface `search(claim, queries) -> list[Evidence]`):

| Retriever | Role | Counts toward verdict? |
|---|---|---|
| `official_search`: web search restricted to the Tier-1 allowlist (`*.gov.in`, `*.nic.in`, nppa.gov.in, cdsco.gov.in, pib.gov.in, rbi.org.in, sebi.gov.in, mospi.gov.in, data.gov.in, indiacode.nic.in, egazette.gov.in, who.int, `*.gov` …) | primary evidence | ✅ |
| `pubmed` (scientific/health claims only) | peer-reviewed primary research | ✅ (lower weight) |
| `factcheck_api` (Google Fact Check Tools) | **lead + context**: shown as "other fact-checkers say"; any official URLs it cites are fetched and become evidence | ❌ (0 weight) |
| `wikipedia` | **lead**: its references to official domains are followed | ❌ (0 weight) |

- **Limits:** at most 6 evidence items per claim, at most 2 per domain. Evidence cache by `(retriever, query_hash)`, 7 days.
- **Snippets:** the ±2 paragraphs around the query terms. `published_at` comes from page metadata or the notification date, otherwise null (which means no recency boost).

### 8.3 Source tiers (`config/source_weights.json`)
| Tier | What | Weight |
|---|---|---|
| T1 | Government, regulators, statute/gazette, official statistics, WHO/UN bodies | 1.0 |
| T1b | Peer-reviewed primary research (PubMed), for `scientific`/`health` claims only | 0.6 |
| CTX | Fact-checkers, Wikipedia, news: context and leads | 0 (shown, never scored) |
| — | Anything else | dropped |

### 8.4 Stance labeler + quote verification
- A cheap LLM labels 10 (claim, snippet) pairs per call: `stance ∈ {SUPPORTS, REFUTES, NOT_ENOUGH_INFO}`, `confidence ∈ {high, med, low}`, and a verbatim `quote`.
- **Code check:** normalized substring, or rapidfuzz `partial_ratio ≥ 90` against the snippet. On failure the stance becomes `NOT_ENOUGH_INFO` and `quote_verified=false`.

### 8.5 Verdict scorer (pure Python: the core of "not a wrapper")
```
c = {high: 0.9, med: 0.6, low: 0.3}[confidence]      w = tier weight (CTX = 0)
r = 0.5 ** (age_years / half_life[claim_type])
    half_life: statistic/financial 2y, event/scheme 3y, scientific/health 5y, historical/quote ∞ (r = 1)
S_sup = Σ w·r·c (SUPPORTS, quote_verified)      S_ref = Σ w·r·c (REFUTES, quote_verified)
W = S_sup + S_ref ;  net = (S_sup − S_ref) / W

if W < 0.8                                   → CANNOT_VERIFY   (reason NO_OFFICIAL_EVIDENCE)
elif min(S_sup, S_ref) ≥ 0.8 and |net| < 0.5 → MISLEADING      (reason OFFICIAL_SOURCES_DISAGREE)
elif net ≥ 0.5                               → TRUE
elif net ≤ −0.5                              → FALSE
else                                         → MISLEADING      (reason PARTIAL_SUPPORT)
confidence = round(min(1, W/3) · |net|, 2)
```
- A context fact-check rating adds a `reason_code` (e.g. `FACTCHECKERS_AGREE` or `FACTCHECKERS_DISAGREE`) but **never changes the label**.
- Constants live in `config/scorer.json`, tuned on `eval/`.
- Output: up to 3 citations per side, ranked by w·r·c, each `{url, title, domain, quote, published_at, stance}`, plus `context_sources` and a `next_step` (§8.8).

### 8.6 Caches
- **ClaimCache:** exact `sha256(normalized text)`, plus a semantic lookup in the S3 Vectors index `claims` (cosine ≥ 0.95).
- TTL: 7 days for statistic/financial/event/scheme, 30 days otherwise. UI: "checked earlier on <date>".

### 8.7 Price & charge checking (pure code)
1. **Normalize** the raw line: brand / strength / form / pack (`"Dolo 650 Tab 15's"` → `dolo`, `650mg`, `tablet`, 15).
2. **Match:** rapidfuzz `token_set_ratio` on brand, then on generic.
   - ≥ 88 → match
   - 70–88 → LLM fallback to generic + strength + form, which **must** map to an existing key
   - otherwise `UNMATCHED` → shown as CANNOT_VERIFY
3. **Region (D-008):**
   1. bill markers (₹/Rs, GSTIN `\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]`, 6-digit pincode, Indian states) → `IN`
   2. `viewer_country`
   3. `IN`

   A detected country with no adapter → every line `UNSUPPORTED_REGION`.
4. **Per-unit maths:** `billed_unit = amount / (qty × units_per_pack)`. Separate the GST if the bill shows it.
5. **Rules, in priority order** (each with the official source + `as_of`):

| Check | Line status | User verdict |
|---|---|---|
| billed_unit excl. GST > NPPA ceiling × 1.02 | `OVER_CEILING` | **OVERCHARGED** |
| billed_unit > printed or official MRP for that brand/pack | `ABOVE_MRP` | **OVERCHARGED** |
| GST rate charged ≠ official rate for that item (tolerance 0.5 pp) | `WRONG_GST` (amount = difference) | **OVERCHARGED** |
| billed_unit > 1.25 × median MRP for the key | `HIGHER_THAN_TYPICAL` | FAIR + tip |
| otherwise | `FAIR` | FAIR |
| no match / no official data | `UNMATCHED` | CANNOT_VERIFY |
| unsupported region | `UNSUPPORTED_REGION` | CANNOT_VERIFY |

   A line can carry multiple findings; the most severe one sets the chip.
6. **Alternative (SHOULD):** a Jan Aushadhi item with the same key → unit price + saving.

### 8.8 Next-step codes (C decides the code; A renders the words)
| Situation | `next_step.code` | params |
|---|---|---|
| OVER_CEILING | `REFUND_THEN_NPPA` | amount, item, ceiling, notification |
| ABOVE_MRP | `REFUND_THEN_LEGAL_METROLOGY` | amount, item, mrp |
| WRONG_GST | `GST_DISPUTE` | charged_rate, official_rate, amount |
| FALSE claim on a scheme/forward | `DONT_SHARE_REPORT` | official_url |
| FALSE/MISLEADING health claim | `CONSULT_DOCTOR` | — |
| TRUE / FAIR | `NO_ACTION` | — |
| CANNOT_VERIFY | `CANNOT_VERIFY_TIPS` | what was searched |

## 9. Shared contracts (`backend/common/models.py`, pydantic v2; frozen at Checkpoint 1; changes need A+B+C)
```python
Document(doc_id, session_id, source_key, kind: "youtube"|"image"|"pdf"|"audio"|"video"|"text",
         source_url | s3_key | text_key, status: "queued"|"running"|"done"|"error",
         title?, duration_s?, lang?, transcript_key?, textract_key?, stats: dict)
Segment(doc_id, seg_id, text, start_s?, end_s?, page?, speaker?)
CandidateClaim(cand_id, doc_id, sentence, context_before, context_after, start_s?, page?,
               speaker?, checkworthiness: float, occurrences: list[float])
Claim(claim_id, doc_id?, text, claim_type, entities: list[str], time_ref?,
      source_span: {start_s?, end_s?, page?}, origin: "scan"|"user")
Evidence(evidence_id, retriever, url, domain, title, published_at?, snippet, tier: "T1"|"T1b"|"CTX", weight)
StanceLabel(evidence_id, stance, confidence, quote, quote_verified: bool)
NextStep(code: str, params: dict)
Citation(url, title, domain, quote, published_at?, stance)
Verdict(claim_id, label: "TRUE"|"FALSE"|"MISLEADING"|"CANNOT_VERIFY", confidence,
        s_support, s_refute, citations: list[Citation], context_sources: list[Citation],
        reason_codes: list[str], next_step: NextStep, checked_at, cache_hit: bool)
BillMeta(pharmacy_name?, gstin?, city?, pincode?, state?, currency_hint?, bill_date?)
BillLineItem(line_no, name_raw, qty?, units_per_pack?, amount, unit_price?, mrp?, gst_rate?, gst_amount?, hsn?)
OfficialRef(type: "ceiling"|"mrp"|"median_mrp"|"gst_rate", value, source_url, as_of, quote?)
ChargeFinding(line_no, name_raw, matched: {key, brand?, generic, strength, form, scheduled}?,
              match_score, region, billed_unit, checks: list[{status, ref: OfficialRef, amount?}],
              status,                    # most severe of checks
              user_verdict: "OVERCHARGED"|"FAIR"|"CANNOT_VERIFY",
              overcharge_amount?, cheaper_alternative: {name, unit_price, saving}?, next_step: NextStep)
ScanResult(doc_id, segments_total, checkworthy_total, checked: list[Verdict],
           unchecked: list[CandidateClaim], charges: list[ChargeFinding],
           cost: {llm_calls, input_tokens, output_tokens, transcribe_min, est_usd})
```
(`ChargeFinding` was `PriceFinding` in older drafts; renamed per D-011 so insurance can reuse it later.)

**Function interfaces**
| Owner | Function | In → Out |
|---|---|---|
| B | `ingest(document)` | Document → Document |
| B | `parse_bill(doc_id)` | → (BillMeta, BillLineItem[]) |
| B | `funnel(doc_id)` | → (top: CandidateClaim[], unchecked: CandidateClaim[]) |
| B | `index_chunks(doc_id)` | → int |
| B | `search_segments(session_id, query, k=5)` | → Segment[] |
| C | `extract_claims(candidates=None, text=None, segments=None)` | → Claim[] |
| C | `verify_claims(claims)` | → Verdict[] (never raises per claim) |
| C | `check_charges(meta, lines, viewer_country)` | → ChargeFinding[] |
| C | `normalize_drug_name(raw)` | → NormalizedDrug (B's loaders import it) |
| A | `compose(results, intent)` | → (content_md, cards) |
| A | `render_next_step(next_step)`, `draft_complaint(finding)` | → str |

Each is plain Python plus a Lambda `handler(event, context)` taking and returning JSON. Every owner ships a `stub.py` returning `tests/fixtures/*.json`.

## 10. Data stores

### 10.1 DynamoDB (on-demand; table names `fc-{env}-<Name>`)
| Table | PK / SK | Owner (stack) | Notes |
|---|---|---|---|
| Sessions | `session_id` | A (DataStack) | GSI `user_id` |
| Messages | `session_id` / `ts#message_id` | A | cards_json |
| Documents | `doc_id` | A | GSI `source_key`, GSI `session_id` |
| Jobs | `job_id` | A | stage, subscribers |
| Connections | `connection_id` | A | GSI `session_id`, TTL 2 h |
| Usage | `user_id` / `date` | A | rate limits |
| Shares | `share_token` | A | message_id, created_at |
| Ledger | `user_id` / `ts#item_id` | A | amount, status found/recovered |
| ClaimCache | `claim_hash` | C (VerifyStack) | TTL |
| EvidenceCache | `retriever#query_hash` | C | TTL 7 d |

### 10.2 S3 (one bucket `fc-{env}-data-<acct>`; prefixes owned as listed)
| Prefix | Owner | Lifecycle |
|---|---|---|
| `uploads/{session}/{upload_id}/` | A | 7 d |
| `text/{source_key}.txt` | B | 7 d |
| `audio/{source_key}/` | B | 1 d |
| `transcripts/{source_key}.json` | B | keep |
| `textract/{doc_id}.json` (redacted) | B | 30 d |
| `reference/india/` | B | keep, versioned |
| `shares/{token}.json` | A | keep |

### 10.3 S3 Vectors
- Index `transcript-chunks` is owned by B (IngestStack).
- Index `claims` is owned by C (VerifyStack).

### 10.4 Config (`config/*.json`, deployed to S3 `config/`)
| File | Owner |
|---|---|
| `limits.json` | A |
| `models.json` | C picks the models; A owns the file |
| `next_steps.json` | A |
| `authorities.json` | A |
| `checkworthy.json` | B |
| `source_weights.json` | C |
| `scorer.json` | C |
| `price.json` | C |

### 10.5 SSM Parameter Store (cross-stack wiring, D-015)
`/fc/{env}/<name>`: bucket name, table names, vector bucket and index names, state machine ARN, Lambda ARNs of B and C tasks. Stacks read parameters instead of using CloudFormation exports.

## 11. Cost design (targets; verify against current AWS pricing before the demo)
| Stage | 4 h video with captions | without captions |
|---|---|---|
| Transcription | $0 | Transcribe at roughly $0.024/min ≈ $5.8 once, then cached |
| Checkworthiness filter | CPU Lambda, negligible | same |
| Embeddings (~50k words) | under 1¢ | same |
| Claim extraction | ~3 calls | same |
| Stance labelling | ~15 batched calls | same |
| **Target** | **under ~$0.25** | **~$6 on the first run, then ~$0** |

**Hard guards:**
- `MAX_SCAN_CLAIMS=25`, `MAX_EVIDENCE_PER_CLAIM=6`, `MAX_LLM_CALLS_PER_JOB=60` (circuit breaker)
- `MAX_VIDEO_HOURS=6`
- per-user per-day limits: 10 jobs, 120 Transcribe minutes, 50 on-demand checks
- AWS Budgets alarms at 50% / 80% / 100%

Every job stores `ScanResult.cost`; the UI shows the cost badge.

## 12. Workstreams
Full briefs: [team/](team/).
- **A: Platform & Experience.**
  - UI, auth, APIs, Router, Step Functions, Notify, Composer
  - next steps, complaints, share links, ledger
  - DataStack and PlatformStack, Amplify, CloudFront, CI/CD
  - observability, budgets
  - contracts and fixtures, integration and demo
- **B: Ingestion & Funnel.**
  - YouTube, Transcribe, Textract, text input, redaction, `parse_bill`
  - segment, checkworthy, dedupe, rank, index, search
  - reference loaders (NPPA, MRP, Jan Aushadhi, GST)
  - IngestStack (container Lambdas in ECR, EventBridge rules, Scheduler)
- **C: Verification & Pricing.**
  - claim extraction, retrievers, source tiers, stance + quote check, **scorer**, caches
  - drug matching, region, ceiling/MRP/GST checks, alternatives, next-step codes
  - eval set + report
  - VerifyStack (Lambdas, secrets, cache tables, claims index)

**Checkpoints:**
1. Contracts, fixtures, stubs, config, empty deploy.
2. On-demand path (A+C).
3. YouTube and text scan (A+B+C).
4. Bill (A+B+C).
5. SHOULD features, caches, cost badge, demo hardening.

## 13. Reliability, security, privacy, observability
- **Reliability:**
  - idempotent jobs by `source_key`; retries; per-claim isolation
  - WebSocket → polling fallback
  - graceful degrade to CANNOT_VERIFY
- **Security:**
  - Cognito JWT on all private routes; a WebSocket Lambda authorizer
  - presigned uploads with type and size conditions
  - least-privilege IAM per Lambda
  - secrets in Secrets Manager
  - S3 SSE + Block Public Access (shares are served via the API, not a public bucket)
  - WAF on CloudFront (rate-based rule) if time allows
- **Privacy:**
  - redact before storage or LLM
  - never log bill text
  - lifecycle deletion
  - shares are PII-free and hide the pharmacy by default
- **Observability:**
  - structured JSON logs (`job_id`, `doc_id`, `stage`); X-Ray
  - metrics: tokens/job, est. $/job, stage latency, verdict mix, CANNOT_VERIFY rate, cache hit rate
  - one CloudWatch dashboard

## 14. Verification / evaluation
- **Scorer unit tests** (≥ 20 cases, including CTX-only evidence → CANNOT_VERIFY).
- **Labelled set:** ~50 claims, including Indian forwards and health claims. Report accuracy, CANNOT_VERIFY rate and $/claim. Tune the thresholds with 10 held out.
- **Funnel:** a 3–4 h captioned hearing within the LLM caps, wall time under 15 min, and an on-demand check of an unflagged statement with a correct timestamp.
- **Bills:**
  - 5–10 bills: one above the NPPA ceiling, one above MRP, one with a wrong GST rate, one with an unknown drug
  - each gives the correct statuses and amounts
- **Region:** a non-IN header + a bill with no markers → unsupported region. No signals at all → India.
- **Forwards:** 5 known fake scheme forwards → FALSE with an official (e.g. PIB) quote, or CANNOT_VERIFY, **never TRUE**.
- **Failure drills:** captions blocked, a retriever timing out, a Bedrock throttle.

## 15. Risks
- **YouTube blocking AWS IPs:** the top demo risk (B tests it on day 1).
- **Freshness of official data:** GST and NPPA prices change; `as_of` is shown everywhere, and figures are confirmed before the demo.
- **Official-only evidence** raises the CANNOT_VERIFY rate. That's intended, so present it as a feature.
- **Web search provider** cost and coverage of official domains (C decides).
- **Licence of the MRP dataset** (B).
- **Bedrock model access approval:** request it on day 1 (A).

## 16. Insurance (LATER)
See PRODUCT §10. It reuses `ChargeFinding`, `OfficialRef`, `NextStep`, complaints and source tiers. It would add an IRDAI rules dataset (B) and a policy-document index (B), with deduction rules owned by C.

## 17. AWS hosting & deployment (D-012, D-013, D-015, D-016)
**Everything is hosted on AWS in `us-east-1`.**

| Layer | AWS service | Owner |
|---|---|---|
| Web app hosting (Expo web static export, CDN, HTTPS, branch previews) | **AWS Amplify Hosting**, connected to the GitHub repo (`main` → demo, PR previews); build command `npx expo export --platform web`, output `dist/` | A |
| Android app | Same Expo codebase → APK/AAB via EAS Build or a local Gradle build; the demo APK is distributed via an S3 presigned link (Play Store later) | A |
| Sign-in | **Amazon Cognito** user pool (email + password; hosted UI optional) | A |
| API edge | **Amazon CloudFront** in front of API Gateway (viewer-country header, caching for `/s/*`, optional WAF) | A |
| APIs | **API Gateway** REST + WebSocket | A |
| Orchestration | **Step Functions** Standard workflow | A (definition) |
| Compute | **Lambda** (Python 3.12, arm64 where possible); container images in **ECR** for yt-dlp/ffmpeg and spaCy | each owner for their Lambdas |
| Events/schedules | **EventBridge** (Transcribe completion), **EventBridge Scheduler** (monthly reference refresh) | B |
| Data | **S3**, **S3 Vectors**, **DynamoDB** | per §10 |
| AI | **Bedrock**, **Textract**, **Transcribe** | B, C |
| Secrets/config | **Secrets Manager** (API keys, proxy), **SSM Parameter Store** (wiring) | C, B, A |
| Monitoring/cost | **CloudWatch** dashboard + alarms, **X-Ray**, **AWS Budgets** | A |
| Access | **IAM Identity Center** users per teammate; CI deploy role via GitHub OIDC | A |

**CDK app (`infra/`, Python), one stack per owner, so nobody edits someone else's stack:**
```
infra/app.py                      # reads -c env=dev-a|dev-b|dev-c|demo
infra/stacks/data_stack.py        # A: bucket, platform tables, vector bucket, SSM params
infra/stacks/platform_stack.py    # A: Cognito, APIs, CloudFront, Router/Notify/Composer, state machine, Amplify app, dashboard, budgets
infra/stacks/ingest_stack.py      # B: ingest/funnel/search Lambdas, ECR images, EventBridge rule, Scheduler, transcript-chunks index
infra/stacks/verify_stack.py      # C: verify/price Lambdas, ClaimCache/EvidenceCache, claims index, secrets
```
**Deploy order:** Data → Ingest and Verify (they publish their Lambda ARNs to SSM) → Platform (reads the ARNs, builds the state machine).

**Environments:**
- `dev-a`, `dev-b`, `dev-c`: personal full copies, deployed by hand with `cdk deploy --all -c env=dev-x`.
- `demo`: deployed only by GitHub Actions from `main`.

Resource names are always `fc-{env}-…`.

**CI (GitHub Actions):**
- on every PR: lint + unit tests + `cdk synth`
- on `main`: `cdk deploy --all -c env=demo` via the OIDC role, and Amplify auto-builds the frontend

**Bedrock:** enable model access in the console on day 1 (A). Model IDs live only in `config/models.json`.
