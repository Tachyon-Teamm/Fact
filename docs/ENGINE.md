# ENGINE.md: How the Search and the Fact-Check Actually Work (v4)

> This is the authoritative spec for the engine. Where ARCHITECTURE.md §6–§8 disagrees, **this file wins** (D-018 to D-031).
> Build order and who does what for the 3-hour build: [BUILD-3H.md](BUILD-3H.md).

## 0. The promise, and the honest limits

**Promise:** for any claim, show the **official passage** that confirms or contradicts it, quoted word for word, dated and linked to the exact spot. The verdict comes from code. If no official source settles it, we say **CANNOT VERIFY** and show what we searched.

**Honest limits** (so nobody oversells this in the demo):
- Open-domain automated fact verification is **not a solved problem**. At the 2025 AVeriTeC shared task, the best system scored about 33% under strict evidence scoring ([overview](https://aclanthology.org/2025.fever-1.15)).
- We get high precision by being **narrow**: official sources only, a small curated official corpus, and CANNOT VERIFY whenever evidence is weak. A high CANNOT VERIFY rate is intended, not a bug.
- We are **not Google**. We don't crawl the web. We do two things that a general search engine does not:
  - search a **curated index of official documents** first
  - **verify quotes in code** and decide the verdict with a deterministic formula

## 1. Where AI is used, and where it is not (D-019)

| Step | Who does it | Can it change the verdict? | Guard |
|---|---|---|---|
| Find claims in the input | LLM | Indirectly (it picks what gets checked) | It must return the **exact span** from the input; code checks the span exists. The user sees "You said" (span) next to "We checked" (claim). |
| Write search queries | Templates first, then LLM | No (it only finds candidates) | Every query is shown in the trace. |
| Retrieve and rank passages | **Code + ranking models** (BM25, embeddings, reranker) | No | Allowlisted domains only. |
| Label each passage SUPPORTS / REFUTES / NOT_ENOUGH_INFO, with a quote | LLM | **Yes, this is the judgment step** | The quote must appear verbatim in the passage (code); it must clear a confidence threshold; it is optionally cross-checked by a grounding model (§6.3). |
| Combine the labels into a verdict | **Code** (scorer, §7) | — | Deterministic; unit-tested. |
| Write the answer | **Templates only** | — | No LLM-written prose anywhere in the answer (D-020). |

So the honest one-liner is: **"AI reads and labels; code checks every quote and decides."** Never say "no AI".

## 2. Pipeline overview

```
input (text | image | PDF | any URL | YouTube)
  └─► 1 EXTRACT text  ─► 2 FIND CLAIMS (≤5, with spans)
          └─► per claim, in parallel:
                3 QUERIES ─► 4 RETRIEVE: Official Corpus (hybrid) + Live Official Web (allowlisted)
                         ─► 5 PASSAGES + RERANK (top 8)
                         ─► 6 STANCE + QUOTE CHECK
                         ─► 7 SCORE (code) ─► 8 ANSWER (templates) + TRACE
```

Latency target: **under 20 s per claim**. Retrieval runs in parallel; stance labelling is one batched call per claim.

## 3. Step 1–2: input and claims

**Inputs accepted (D-022):**

| Input | How we read it |
|---|---|
| Pasted text (forwards) | As is; strip "Forwarded" headers; keep URLs as metadata |
| Image (screenshot or photo) | Textract `DetectDocumentText` (`AnalyzeExpense` if it looks like a bill) |
| PDF | `pypdf` text; Textract if there is no text layer |
| Any web URL | Fetch, then extract the main text (`trafilatura`) |
| YouTube URL | Captions via `youtube-transcript-api` (no Transcribe in the 3-hour build) |
| Audio/video file | **LATER** (Transcribe) |

**Claim finding:**
- Long inputs (transcripts, articles): first run the rule-based checkworthiness score (ARCHITECTURE §7.4, no LLM). Send only the top 20 sentences to the LLM.
- The LLM (cheap model, temperature 0, JSON schema) returns up to **5** claims: `{claim, span, claim_type, entities}`.
  - `claim` is decontextualized (pronouns resolved, time explicit).
  - `span` must be copied from the input. Code checks it with an exact match or rapidfuzz `partial_ratio ≥ 90`. A claim whose span fails is dropped.
- A short single question from the user ("Is X true?") is used directly as one claim.

## 4. Step 3–4: search (the "search engine")

### 4.1 Queries
- **Templates** (always): `"<entities> <numbers>"`, `"<claim keywords>"`, `"<scheme/drug name> official"`.
- **LLM** (one call): 2 extra queries, including a likely *official* phrasing (e.g. "PM scheme ₹5000 women" → "PIB Fact Check fake scheme women ₹5000").
- Max 4 queries per claim. All of them are shown in the trace.

### 4.2 Retriever A: the Official Corpus (our own index, D-021)
This is the part that makes it a search engine rather than a search API with filters.
- **What's in it (curated before the demo; B owns it):**
  - PIB Fact Check posts and PIB press releases
  - WHO fact sheets and myth-busters
  - MoHFW and ICMR advisories
  - the NPPA ceiling-price list
  - MyScheme / ministry scheme pages
  - key RBI and SEBI investor alerts
- **Every record:** `{doc_id, url, title, publisher, tier, published_at, fetched_at, sha256, text}`.
- **Chunking:** passages of about 250 words with 50 words of overlap. Each passage keeps `char_start`/`char_end` in the document and the `page` (for PDFs).
- **Index:**
  - **BM25** keyword index (`rank_bm25`)
  - **dense** embeddings (Bedrock Titan Text Embeddings V2, 512 dimensions)
  - built offline into `data/corpus/passages.jsonl` + `data/corpus/vectors.npy` (committed to git, bundled into the Lambda, loaded into memory; BM25 is rebuilt at load time) (a few thousand passages fit easily; no vector database needed for the hackathon)
- **Query:** BM25 top 50 + dense top 50, fused with **Reciprocal Rank Fusion** (`score = Σ 1/(60 + rank)`), keep the top 30.

### 4.3 Retriever B: live official web (fallback and freshness)
- **Exa** `/search` with `includeDomains` set to the allowlist (PRODUCT §11), using `contents.text` for full text. Exa treats domain filters as hard constraints ([Exa docs](https://exa.ai/docs/reference/search-best-practices)). **Fallback provider: Tavily** with a hard domain filter.
- At most 5 results per query. The full text is chunked exactly like the corpus. PDF links are downloaded and parsed (`pypdf`).
- **Every fetched page is snapshotted** to S3 (`evidence/{sha256}.txt` + `fetched_at`). The card can then show "archived copy" if the page later changes (D-024).

### 4.4 Retriever C: context leads (never scored)
- **Google Fact Check Tools** `claims:search` ([API](https://developers.google.com/fact-check/tools/api/)). Results are shown as "Other fact-checkers say" (tier CTX, weight 0).
- Official URLs cited inside a fact-check are added to Retriever B's fetch list. That's how a fact-checker can *lead* us to proof without *being* the proof.

### 4.5 Source tiers (unchanged from ARCHITECTURE §8.3)
| Tier | What | Weight |
|---|---|---|
| T1 | Government, regulators, gazette, official statistics, WHO/UN | 1.0 |
| T1b | Peer-reviewed research (scientific/health claims only) | 0.6 |
| CTX | Fact-checkers, Wikipedia, news | 0 (shown, never scored) |
| — | Anything else | dropped before ranking |

## 5. Step 5: rerank
- Candidate passages are the corpus top 30 plus the web passages, deduplicated by `sha256(passage)`.
- **Cohere Rerank 3.5 on Amazon Bedrock** (`cohere.rerank-v3-5:0`; listed for `us-east-1` in the [AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/rerank-supported.html)) scores each (claim, passage) pair.
- Keep the **top 8**, with at most **2 per domain** so one site can't drown out the others.
- A passage with a rerank score below `config/engine.json: min_rerank` (start at 0.2, tune on eval) is dropped and logged in the trace as `low_relevance`.

## 6. Step 6: stance, quote check, cross-check

### 6.1 Stance labelling (LLM, one batched call per claim)
- **Input:** the claim + the 8 passages, numbered.
- **Output per passage:** `{stance: SUPPORTS|REFUTES|NOT_ENOUGH_INFO, confidence: high|med|low, quote}`.
- **Prompt rules:**
  - the quote must be copied verbatim and be the shortest sentence that justifies the stance
  - "if the passage is about a related but different thing, answer NOT_ENOUGH_INFO"
  - temperature 0

### 6.2 Quote verification (code)
- Normalize both texts (Unicode NFKC, collapse whitespace, unify quotes and dashes).
- Accept the quote if it is an exact substring, or rapidfuzz `partial_ratio ≥ 92`. Otherwise force `NOT_ENOUGH_INFO` and set `quote_verified=false`, with trace reason `quote_not_found`.
- Record the quote's `char_start`/`char_end` in the source document so we can build the deep link (§8).

### 6.3 Cross-check (if time allows; `config/engine.json: cross_check=true`)
- For each `SUPPORTS`: run **Bedrock Guardrails contextual grounding** with `grounding_source = passage`, `query = claim`, `guard_content = claim` ([AWS docs](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-contextual-grounding-check.html)).
  - grounding score `< 0.75` → downgrade to `NOT_ENOUGH_INFO`, trace reason `not_grounded`
  - this is an independent, non-generative check that the claim really follows from the passage
- **After the hackathon:** replace or extend this with a dedicated grounding checker such as MiniCheck ([paper](https://arxiv.org/abs/2404.10774)) and evaluate both on `eval/`.
  - **Licence:** check before any commercial use. Bespoke-MiniCheck-7B is CC BY-NC 4.0 ([model card](https://huggingface.co/bespokelabs/Bespoke-MiniCheck-7B)).

## 7. Step 7: the scorer (pure Python, `backend/verify/scorer.py`)
This is ARCHITECTURE §8.5, kept as is, with constants in `config/scorer.json`:
```
c = {high: 0.9, med: 0.6, low: 0.3}[confidence]     w = tier weight (CTX = 0)
r = 0.5 ** (age_years / half_life[claim_type])       # no date → r = 0.8 (documented penalty)
S_sup = Σ w·r·c over SUPPORTS with quote_verified
S_ref = Σ w·r·c over REFUTES  with quote_verified
W = S_sup + S_ref ; net = (S_sup − S_ref) / W

W < 0.8                                → CANNOT_VERIFY  (NO_OFFICIAL_EVIDENCE)
min(S_sup,S_ref) ≥ 0.8 and |net| < 0.5 → MISLEADING     (OFFICIAL_SOURCES_DISAGREE)
net ≥ 0.5                              → TRUE
net ≤ −0.5                             → FALSE
else                                   → MISLEADING     (PARTIAL_SUPPORT)
confidence = round(min(1, W/3) · |net|, 2)
```
- **One change** from v3: an undated source gets `r = 0.8` instead of no recency term, so undated pages can't outweigh dated official notices.
- **Meaning in plain words:** one high-confidence, verified, official quote (0.9) is enough for a verdict. Two weak ones are not.

## 8. Step 8: the answer and the trace

### 8.1 Answer (templates only, D-020)
```
[VERDICT BADGE]  confidence 0.78
You said:   "…exact span from the input…"
We checked: "decontextualized claim"
Evidence map:  3 official sources refute · 0 support · 2 fact-checkers agree (context)
[1] "verbatim quote…" — PIB Fact Check, 14 Mar 2026  ↗ (opens at the quoted sentence)  · archived copy
[2] "verbatim quote…" — WHO, 2 Feb 2025 ↗
Next step: Don't share this forward. Report it to PIB Fact Check.
▸ How we checked (trace)
```

### 8.2 Links that land on the quoted sentence (D-024)
- **HTML pages:** `url#:~:text=<first ~8 words of the quote>` (a URL text fragment; Chrome, Edge and Safari scroll to it and highlight it).
- **PDFs:** `url#page=N`.

### 8.3 Trace ("How we checked"; shown for every verdict, D-023)
```json
{"queries": ["…"], "searched": {"corpus": 30, "web": 12, "factcheck_api": 2},
 "kept": [{"n":1,"url":"…","tier":"T1","rerank":0.81,"stance":"REFUTES","quote_verified":true}],
 "rejected": [{"url":"…","reason":"not_allowlisted|low_relevance|quote_not_found|not_grounded|duplicate"}],
 "scores": {"S_sup":0,"S_ref":1.62,"W":1.62,"net":-1}}
```
This is our answer to "how do we know you didn't cherry-pick": everything we looked at, and why each item was kept or dropped.

## 9. Bills (in scope tonight; the biggest wow)
Pure arithmetic, unchanged (ARCHITECTURE §8.7). Use the NPPA ceiling list for about 30 common drugs loaded into the corpus. A bill line that can't be matched is CANNOT VERIFY. Build it in parallel (B lane 3, C lane 3). Add a complaint draft (template) and a Jan Aushadhi alternative when the data is loaded.

## 10. Evaluation (must exist before the demo)
- `eval/claims.jsonl`: 20 claims with known answers:
  - 8 PIB-debunked forwards → FALSE
  - 5 WHO health myths → FALSE
  - 4 true official facts → TRUE
  - 3 opinions → CANNOT_VERIFY
- `python eval/run.py` prints the accuracy, the CANNOT VERIFY rate, the number of **TRUE given to a known-false claim (must be 0)** and the average latency.
- Run it after every prompt or threshold change.
- Show the number in the demo. Measured honesty is the S+ move.
