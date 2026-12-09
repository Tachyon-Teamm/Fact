# Brief B: Ingestion & Cost Funnel (+ Official Reference Data)

> ⚠️ **Superseded for the hackathon:** use [../tasks/README.md](../tasks/README.md) and your file in `docs/tasks/`. This v3 brief stays for after the hackathon.

> Prerequisites: [PRODUCT.md](../PRODUCT.md), [ARCHITECTURE.md](../ARCHITECTURE.md) §5, §7, §10, §11, §17, [DECISIONS.md](../DECISIONS.md), [00-overview.md](00-overview.md).

## Mission
Turn raw input (YouTube links, audio/video files, bill photos, PDFs and pasted forwards) into clean, timestamped, **PII-free** text. Then **shrink it cheaply**: pick the few claims worth checking and index the rest so any statement can be found later. You are the system's main cost lever.

You also build and keep fresh the **official India reference data** that C's charge checks use: NPPA ceiling prices, MRP, Jan Aushadhi and GST rates.

## In scope
- **YouTube:** URL parsing, metadata, captions, yt-dlp audio fallback, splitting audio longer than 3 h, **Amazon Transcribe** jobs + EventBridge completion → Step Functions task token
- **Uploaded audio/video** (the same Transcribe path)
- **Textract:** `AnalyzeExpense` (bills) and `DetectDocumentText` (documents), sync and async
- **Pasted text / forwards:** normalize → segments
- Document classification (bill vs text), **PII redaction**, `parse_bill`
- The funnel: segmentation, checkworthiness, dedupe, rank, unchecked list
- Chunking + Titan embeddings + the **S3 Vectors** `transcript-chunks` index; `search_segments`
- The transcript/text cache by `source_key`
- Reference loaders: `nppa.py`, `mrp_dataset.py`, `jan_aushadhi.py`, `gst_rates.py` + a monthly refresh schedule
- **Your own AWS stack: `IngestStack`**

## Out of scope
- Claim rewriting, evidence, scoring and charge rules: that's C. You load the data; C applies the rules.
- UI, API and the state-machine definition: that's A. You provide the task Lambdas.

## Owned paths
`backend/ingest/`, `backend/funnel/`, `backend/search/`, `data/loaders/`, `config/checkworthy.json`, `infra/stacks/ingest_stack.py`, `tests/unit/ingest|funnel|search|loaders/`

## Your AWS hosting & deployment responsibilities (`infra/stacks/ingest_stack.py`)
Everything below runs in **your** stack, named `fc-{env}-…`, in `us-east-1`:
1. **Lambdas** (Python 3.12):
   - `ResolveSource`, `FetchCaptions`, `TextToSegments`, `TextractAnalyze`, `ClassifyDoc`, `ParseBill`, `NormalizeTranscript`
   - `Funnel` (or split into Segment / Checkworthy / Dedupe / Rank), `IndexChunks`, `SearchSegments`
   - `TranscribeCallback`
2. **Container-image Lambdas in Amazon ECR:**
   - `DownloadAudio` (yt-dlp + ffmpeg; 15 min timeout, 6 GB ephemeral storage, 2–3 GB memory)
   - the funnel image with spaCy `en_core_web_sm` baked in

   Build them with CDK `DockerImageFunction` (arm64 if all dependencies support it).
3. **Amazon Transcribe:** an IAM role allowing `transcribe:StartTranscriptionJob` + S3 read/write on `audio/` and `transcripts/`.
4. **EventBridge rule:** "Transcribe Job State Change" (COMPLETED/FAILED) → `TranscribeCallback`, which looks up the task token (stored in DynamoDB `Jobs` or as a job tag) and calls `SendTaskSuccess`/`SendTaskFailure`.
5. **Textract:**
   - IAM for `AnalyzeExpense`, `StartExpenseAnalysis`, `DetectDocumentText`, `StartDocumentTextDetection`
   - for async jobs: an SNS topic + a completion Lambda, or Step Functions polling (pick one and document it in your PR)
6. **S3 Vectors:**
   - create the index `transcript-chunks` (dimension = Titan v2 output size, cosine) in A's vector bucket (name from SSM)
   - store its name in SSM `/fc/{env}/vectors/transcript-chunks`
7. **EventBridge Scheduler:** a monthly job running the reference loaders → `reference/india/`.
8. **Secrets Manager:** `fc/{env}/youtube-proxy` (optional).
9. **Publish every task Lambda ARN** to SSM `/fc/{env}/lambda/<Name>`; A's state machine reads them.
10. **Least-privilege IAM** per Lambda: only the S3 prefixes you own (§10.2), and only the Textract/Transcribe/Bedrock actions you use.

## Interfaces you provide
```python
ingest(document: Document) -> Document                    # sets status/title/duration/lang + transcript_key | textract_key | text_key
parse_bill(doc_id: str) -> tuple[BillMeta, list[BillLineItem]]   # redacted; includes gst_rate/gst_amount/hsn/mrp if printed
classify_document(doc_id: str) -> Literal["bill", "text"]
funnel(doc_id: str) -> tuple[list[CandidateClaim], list[CandidateClaim]]   # (top ≤ MAX_SCAN_CLAIMS, unchecked)
index_chunks(doc_id: str) -> int                          # no-op if source_key already indexed
search_segments(session_id: str, query: str, k: int = 5) -> list[Segment]
```
Ship `backend/ingest/stub.py`, `backend/funnel/stub.py` and `backend/search/stub.py` (returning fixtures) at **Checkpoint 1**.

**You consume:**
- A's `backend/common/*`: models, `aws.py`, `bedrock.embed`, `cost.py`, `config.py`
- C's `backend/price/normalize.py` (`normalize_drug_name`) for loader keys. Until C ships it, agree on the key format `generic|strength|form`.

## Tasks (in order)

### Phase 1: De-risk (day 1)
1. **YouTube-from-AWS test:**
   - deploy a throwaway Lambda that fetches captions for 3 public videos and tries a `yt-dlp` audio download
   - record the result in DECISIONS.md (open decision "YouTube proxy")
   - if AWS is blocked: add the `YT_PROXY_URL` secret path and tell A to make "upload the audio file" prominent in the app
2. Choose the **MRP dataset** and check its licence; record it in DECISIONS.md.
3. **Find the official sources** for the NPPA ceiling price list and the current **CBIC GST rates for medicines** (rates changed in Sep 2025). Save their URLs and dates in `data/loaders/SOURCES.md`.
4. Stubs + fixtures review with A.

### Phase 2: Ingestion
5. `youtube.py`:
   - ID parser (watch / youtu.be / shorts / embed / `t=`); reject playlists and live streams
   - metadata; reject if > `MAX_VIDEO_HOURS`
   - captions: manual en, then auto en, then translated en
6. **Cache:** `transcripts/{source_key}.json` (normalized `Segment[]`) is checked first, always.
7. **Audio path:**
   - `DownloadAudio` → `audio/{source_key}/part-N.m4a`, split ≤ 3 h (Transcribe's limit is 4 h per job); uploaded audio/video files take the same path
   - `transcribe.py`: one job per part (`en-US`, or `en-IN` for Indian sources; speaker labels, max 10), merge with offsets, record minutes in the cost tracker
8. `text.py` (pasted forwards):
   - strip "Forwarded", emojis and repeated line breaks; keep URLs in `Document.stats.urls`
   - sentence split → `Segment[]` saved at `text/{source_key}.txt` + segments JSON
9. `textract.py`: sync for images, async for PDFs. **Run redaction before storing anything.**
10. `classify.py`: a bill if it has ≥ 2 LineItems **and** (a pharmacy keyword, GSTIN regex, drug-licence no., or ≥ 1 fuzzy drug match).
11. `redact.py`:
    - remove patient/doctor names, phones, emails and patient address
    - keep pharmacy name, GSTIN, city, pincode and state
    - tests on synthetic bills **assert that no PII survives**
12. `bill.py` → `parse_bill`:
    - map Textract fields (ITEM, QUANTITY, PRICE, UNIT_PRICE, plus columns such as MRP, pack, HSN, GST %, CGST/SGST amounts)
    - handle Indian quirks: `15's`, `1x10`, "Strip", CGST + SGST split (sum them into `gst_rate`), discounts
    - `BillMeta.currency_hint` from ₹ or "Rs"

### Phase 3: The cost funnel
13. `segment.py`: sentences with timestamps or speaker; un-punctuated captions are split on > 1.5 s pauses or 30 words.
14. `checkworthy.py`: scoring per §7.4, weights in `config/checkworthy.json`; ≥ 40 labelled unit-test sentences (hearing procedure, opinions, statistics, scheme forwards, health claims).
15. `dedupe.py`: `bedrock.embed` in batches; greedy clusters at cosine ≥ 0.90; keep the top member with `occurrences`.
16. `rank.py`:
    - `score + 0.5·log(occurrences)`, at most 5 per 30-min window, top N → `top`, the rest → `unchecked`
    - short-text shortcut: ≤ 15 segments → every checkworthy segment goes to `top`
    - write `segments_total` and `checkworthy_total` into Document.stats

### Phase 4: Search
17. `chunk.py`: 60 s windows with 15 s overlap (text/documents: ~200 tokens).
18. `index.py`: embed → `transcript-chunks` keyed by `source_key`; skip if already indexed.
19. `search.py`: resolve the session's source_keys (Documents GSI) → vector query with a metadata filter → `Segment[]`.

### Phase 5: Official reference data
20. Loaders write `reference/india/*.json`. **Every record carries `source_url` and `as_of`:**

| Loader | Output |
|---|---|
| `nppa.py` | `nppa_ceiling.json`: `{key, generic, strength, form, unit, ceiling_excl_gst, notification_ref, notification_date, source_url}` |
| `mrp_dataset.py` | `mrp_brands.json` (`{key, brand, manufacturer, pack_size, units_per_pack, mrp, mrp_per_unit}`) + `mrp_median.json` |
| `jan_aushadhi.py` | `jan_aushadhi.json`: `{key, product_name, unit_price, source_url}` |
| `gst_rates.py` | `gst_rates.json`: `{hsn_or_category, rate, effective_from, notification_ref, source_url}` |

21. Coverage check: every drug on the demo bills must be present. Add a `make refdata` command.
22. The monthly Scheduler refresh, plus a `reference/india/as_of.json` summary.

## Acceptance criteria
- [ ] A captioned 5-min video ingests in under 15 s; a second request never touches YouTube.
- [ ] A 3–4 h hearing: `funnel` uses **0 LLM calls**, finishes in under 2 min, and returns ≤ 25 top claims spread across the timeline. Log the % of sentences dropped (expect > 70%).
- [ ] An uncaptioned video or uploaded audio → Transcribe; the timestamps are correct across split parts (spot-check 3).
- [ ] A pasted forward → segments in under 2 s; the URLs are kept in stats.
- [ ] `search_segments("<paraphrase of something said at 2h13m>")` → that segment in the top 3.
- [ ] 5 sample bills: every line extracted with qty/amount/GST where printed; **redaction tests prove no patient name or phone survives**.
- [ ] The same source is never transcribed or embedded twice.
- [ ] Reference data loads in under 1 s at cold start, covers the demo drugs, and every record has `source_url` + `as_of`.
- [ ] IngestStack deploys cleanly to `dev-b` and `demo`; every Lambda ARN is in SSM; IAM is least-privilege.

## Risks
- **YouTube blocking AWS IPs** is the #1 demo risk (task 1).
- **Bill layout variety:** collect sample bills early and share them in `tests/fixtures/inputs/bills/`.
- **Official PDFs** (NPPA, CBIC) can be awkward to parse. Hand-curate a demo subset if needed, but keep the source URL and date.
- **Container image size** (spaCy, ffmpeg): keep the images slim.

## Definition of done
- IngestStack is deployed in `demo` from `main`
- stubs can be switched off and the real functions pass the criteria above
- reference data is in S3 with sources documented in `data/loaders/SOURCES.md`
