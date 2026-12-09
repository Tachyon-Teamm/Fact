# B: Search Engine + Inputs + Bills Implementation Plan (Rupesh)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Official Corpus search engine, the readers for every input type, and bill parsing, all behind the frozen functions in `backend/{search,ingest,bills}/api.py`.

**Architecture:** Crawl curated official pages into `data/corpus/docs.jsonl`, then chunk them into passages with character offsets. Search with BM25 + Titan V2 cosine, fused by Reciprocal Rank Fusion. Commit the built files so they ship inside the Lambda. Input readers turn text, URLs, PDFs, images and YouTube into `InputText`.

**Tech Stack:** Python 3.12, httpx, trafilatura, pypdf, youtube-transcript-api, rank-bm25, numpy, boto3 (Bedrock Titan, Textract).

**Spec:** [../ENGINE.md](../ENGINE.md) §3, §4.2, §9 · contract: `backend/common/models.py`

## Global Constraints
- Python 3.12; dependencies go in `requirements/b.txt` only.
- Edit only B paths (README ownership table). Never change a signature in an `api.py`.
- Every corpus record has `url, title, publisher, tier, fetched_at, sha256`, and `published_at` when the page shows a date. **Only T1/T1b domains** from `config/source_weights.json` go in the corpus.
- **Never invent official figures.** Reference prices and rates are copied from the official document, with `source_url`, `as_of` and `quote`.
- Never log bill text. Redact patient/doctor names, phones and emails before storing.
- Crawling: a generic User-Agent (`FactCheckBot/0.1`), at most 2 requests/second per domain, respect robots.txt.
- Embeddings: `amazon.titan-embed-text-v2:0`, `dimensions=512`, `normalize=true`.

## Review Focus
1. **A query with no good match** must return low-scored or no passages, not confident nonsense. Test: `search_corpus("xyzzy qwerty")` returns `[]` or every score `< 0.02`.
2. **Hindi or mixed-script text** in a forward must not crash ingest. Test: `read_input(text="सरकार दे रही है ₹5000")` returns 1+ segments.
3. **A URL that times out or returns 403** gives `InputText` with a clear error segment instead of an exception. Test with a mocked 403.
4. **A YouTube video with no captions** raises `UserFacingError`-style `ValueError("no_captions")`, which C shows as a friendly message. Test with a mocked transcript error.
5. **A blurry bill with 0 line items** returns `is_bill=False` and falls back to the text path. Test with a Textract sample that has no `LineItemGroups`.

---

### Task B1: Corpus crawler (no AWS needed; start immediately)

**Files:**
- Create: `data/corpus/sources.json`, `backend/search/crawl.py`, `tests/search/test_crawl.py`, `tests/search/pages/pib_sample.html`

**Interfaces:**
- Produces: `data/corpus/docs.jsonl`, one JSON per line: `{doc_id, url, title, publisher, tier, published_at, fetched_at, sha256, text}`
- Produces: `tier_for(url: str) -> Literal["T1","T1b"] | None` (None means not allowlisted, so skip)

- [ ] **Step 1: Write the failing tests:**
  - `test_tier_for`: `pib.gov.in/x` → `"T1"`, `www.who.int/x` → `"T1"`, `pubmed.ncbi.nlm.nih.gov/1` → `"T1b"`, `wikipedia.org/x` → `None`, `evilgov.in.com` → `None`
  - `test_extract_record`: the saved HTML gives non-empty `text`, the `<title>`, and a `sha256` equal to `sha256(text)`
- [ ] **Step 2: Run** `pytest tests/search/test_crawl.py -v`. Expected: FAIL (module not found).
- [ ] **Step 3: Implement:**
  - `tier_for` (host equals the domain or ends with `.domain`)
  - `extract_record(url, html, publisher) -> dict` (trafilatura)
  - `crawl(sources_path, out_path, max_pages)`: BFS from the seed URLs, same-domain links only, follows a `link_prefixes` filter per source, follows PDF links with pypdf text, dedupes by sha256
- [ ] **Step 4: Seed `data/corpus/sources.json`** with `{publisher, seeds[], link_prefixes[], max_pages}` for:
  - PIB Fact Check + PIB releases (`pib.gov.in`, `factcheck.pib.gov.in`)
  - WHO fact sheets + myth-busters (`who.int/news-room/fact-sheets`, `who.int/.../myth-busters`)
  - MoHFW advisories, ICMR
  - NPPA (`nppa.gov.in`)
  - MyScheme (`myscheme.gov.in`)
  - RBI and SEBI investor alerts
- [ ] **Step 5: Run the tests (PASS), then the crawl:** `python -m backend.search.crawl --max-pages 1500`. Expected: `docs.jsonl` with 300+ records. Spot-check 5 records by hand.
- [ ] **Step 6: Commit** `data/corpus/sources.json data/corpus/docs.jsonl backend/search/crawl.py tests/search/` with `feat(search): official corpus crawler + first crawl`.

### Task B2: Chunker + BM25 (no AWS)

**Files:** Create `backend/search/chunk.py`, `backend/search/bm25.py`, `tests/search/test_chunk.py`

**Interfaces:**
- Consumes: `docs.jsonl` records (B1)
- Produces: `chunk(record: dict, size=250, overlap=50) -> list[Passage]` with `origin="corpus"` and `passage_id = sha256(text)`; `char_start`/`char_end` index into `record["text"]`
- Produces: `Bm25(passages).top(query, k) -> list[tuple[int, float]]`

- [ ] **Step 1: Failing tests:**
  - `record["text"][p.char_start:p.char_end] == p.text` for every passage
  - the overlap means the word at the end of passage 1 appears in passage 2
  - BM25: a query containing "5000 women scheme" ranks the passage containing it first
- [ ] **Step 2: Run** (FAIL) → **Step 3: implement** (split on words, keeping character spans; BM25 tokens lowercased, with simple punctuation stripping) → **Step 4: run** (PASS)
- [ ] **Step 5: Commit** `feat(search): chunker with offsets + BM25`

### Task B3: Embeddings, RRF, real `search_corpus` (needs Bedrock Titan)

**Files:**
- Create: `backend/search/embed.py`, `backend/search/build.py`, `backend/search/index.py`, `tests/search/test_search.py`
- Modify: `backend/search/api.py` (body only)

**Interfaces:**
- Produces: `data/corpus/passages.jsonl` + `data/corpus/vectors.npy` (float32, shape `[n, 512]`, rows aligned with passages), built by `python -m backend.search.build`
- Produces: `rrf(rankings: list[list[int]], k=60) -> list[tuple[int, float]]`
- `search_corpus(query, k=30) -> list[Passage]`: BM25 top 50 + cosine top 50 → RRF → top k, `Passage.score` = the RRF score, best first

- [ ] **Step 1: Failing tests (a fake embedder is injected, so they run offline):**
  - `rrf([[1,2,3],[3,1]])` ranks `1` first and includes `3` in second place
  - `search_corpus` returns ≤ k passages, sorted by score descending
  - Review Focus 1: a nonsense query returns `[]` or all scores `< 0.02`
- [ ] **Step 2: Run** (FAIL) → **Step 3: implement:**
  - `embed(texts) -> np.ndarray`: Bedrock `invoke_model`, 8 threads
  - the index loads lazily once per process
- [ ] **Step 4: Run** (PASS), then build the real index: `python -m backend.search.build`
- [ ] **Step 5: Smoke check:** `python -c "from backend.search.api import search_corpus as s; [print(round(p.score,4),p.url) for p in s('free 5000 rupees women scheme',5)]"` shows official URLs
- [ ] **Step 6: Commit** `feat(search): hybrid RRF search over official corpus` (include `passages.jsonl` and `vectors.npy`; keep them under 50 MB)

### Task B4: Input readers, real `read_input` (URL/text/PDF without AWS; images need Textract)

**Files:**
- Create: `backend/ingest/{text.py,url.py,pdf.py,youtube.py,image.py}`, `tests/ingest/test_ingest.py`
- Modify: `backend/ingest/api.py` (body only)

**Interfaces:**
- Produces: `read_input(req) -> InputText`. Route on `req.url` (YouTube vs other), else on `req.upload_key` + `req.content_type` (PDF vs image), else on `req.text`.
- Segments are sentences. YouTube segments carry `start_s`; PDF segments carry `page`.
- `is_bill=True` when the image or PDF has 2+ expense line items AND (a GSTIN, a pharmacy keyword, or a drug-licence number) (ARCHITECTURE §7.2).

- [ ] **Step 1: Failing tests:**
  - `text`: a forward with a "Forwarded" header gets the header stripped and produces 2 sentences
  - Review Focus 2: Hindi text works
  - `url`: a mocked HTML page produces the main text, not the navigation
  - Review Focus 3: a 403 gives an error segment
  - `youtube`: all URL forms (`watch?v=`, `youtu.be/`, `shorts/`, `&t=`) parse to the same ID; a mocked transcript gives `start_s` values
  - Review Focus 4: no captions → `ValueError("no_captions")`
  - `pdf`: a 2-page sample produces segments with `page` 1 and 2
- [ ] **Step 2: Run** (FAIL) → **Step 3: implement** (image: Textract `DetectDocumentText`, joined LINE blocks) → **Step 4: run** (PASS)
- [ ] **Step 5: Commit** `feat(ingest): read text, URL, PDF, YouTube and images`

### Task B5: Bills, real `parse_bill` + official price data

**Files:**
- Create: `backend/bills/textract.py`, `backend/bills/redact.py`, `tests/bills/test_bills.py`, `tests/bills/analyze_expense_sample.json` (synthetic, no real PII)
- Create: `data/reference/india/nppa_ceiling.json`, `jan_aushadhi.json`, `gst_rates.json` (schema in `data/reference/india/README.md`)
- Modify: `backend/bills/api.py` (body only)

**Interfaces:**
- Produces: `parse_bill(req) -> (BillMeta, list[BillLineItem])`. Maps `AnalyzeExpense` `LineItemGroups` → `BillLineItem` (`ITEM`→`name_raw`, `QUANTITY`→`qty`, `PRICE`→`amount`, `UNIT_PRICE`→`unit_price`) and `SummaryFields` → `BillMeta` (`VENDOR_NAME`→`pharmacy_name`, plus GSTIN by regex `\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]`).
- C reads the reference files directly. **The data must be real:** about 30 common medicines (paracetamol, amoxicillin, metformin, atorvastatin, pantoprazole, azithromycin, cetirizine…), each with the NPPA notification URL, date and the exact line.

- [ ] **Step 1: Failing tests:**
  - the sample JSON produces 3 lines with the right amounts
  - the patient name and phone in the sample are absent from every output field
  - Review Focus 5: 0 line items → `[]`
- [ ] **Step 2: Run** (FAIL) → **Step 3: implement** → **Step 4: run** (PASS)
- [ ] **Step 5:** fill the reference JSON from nppa.gov.in, janaushadhi.gov.in and the current CBIC GST notification. Check the September 2025 GST changes on medicines.
- [ ] **Step 6: Commit** `feat(bills): AnalyzeExpense parsing, redaction, official reference data`

### Task B6: Demo inputs
**Files:** `tests/fixtures/inputs/` is frozen, so use `data/demo/` instead: `forwards/*.txt` (5 fake forwards PIB has debunked, 2 true ones), `screenshots/*.png` (2), `youtube.txt` (1 short captioned video), `bills/*.jpg` (2 synthetic bills: one above the NPPA ceiling, one fair).
- [ ] Each fake forward's debunk **must be in the corpus**: check that `search_corpus(<forward>)[0].url` is the PIB debunk.
- [ ] Commit `feat(search): demo inputs verified against corpus`.
