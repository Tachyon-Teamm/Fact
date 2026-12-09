# PRODUCT.md: The Product, in Full Detail

> **Who this is for:** every teammate **and every teammate's AI coding agent**. Read it before writing any code.
> It explains *what* we are building and *why*. [ARCHITECTURE.md](ARCHITECTURE.md) explains *how*. [team/](team/) says *who does what*. [DECISIONS.md](DECISIONS.md) records *what we decided and why*.
> If code and this document disagree, this document wins until a decision in DECISIONS.md changes it.

---

## 1. The pitch (verbatim, from the founder)

> **Subject: A search engine for verified facts and fair charges**
>
> **Summary**
> We propose a search engine that answers one question: is this true? Users search with a photo of a bill, a forwarded message, or a link to a video. The engine returns answers based only on official primary sources. Each result states whether the claim or charge is true, false, misleading, overcharged, or cannot be verified. It shows the source, quoted and dated, and gives a clear next step.
>
> **Problem**
> People make health and money decisions based on information they cannot check. Videos and messages make claims about medicines, investments and government schemes. Bills and insurance decisions contain charges and deductions that most people cannot assess. The official rules, prices and facts are public, but they are scattered and hard to apply. Current search tools return opinions or secondary content, not proof. The result is lost money, poor decisions and declining trust.
>
> **Product**
> The user submits a photo, text or video link. The engine identifies each claim or charge and checks it against official sources:
> - Videos: the most important factual claims are checked first.
> - Bills: every line is checked against the official price, tax rate or rule.
> - Insurance decisions: each deduction is checked against regulations and policy terms.
>
> Every result includes its evidence. When no official source exists, the engine says so.
>
> Additional value for the user:
> - tracking of overcharges and savings over time;
> - lower-cost official alternatives;
> - complaints prepared for the correct authority;
> - results that can be shared.

---

## 2. One-line definition
**A "Is this true?" engine.** You give it a bill photo, a forwarded message or a video link. It answers TRUE / FALSE / MISLEADING / OVERCHARGED / CANNOT VERIFY, quoting a dated **official primary source**, and tells you what to do next.

## 3. The problem, in plain terms
- People act on health and money information they can't check: WhatsApp forwards about medicines and government schemes, YouTube finance "gurus", long political hearings, pharmacy bills, insurance claim deductions.
- The truth **is** public: NPPA ceiling prices, GST rates, government scheme rules, official statistics, WHO/ICMR guidance. But it is scattered across PDFs and portals, and hard to apply to *your* case.
- Search engines and chatbots return opinions or secondary content (blogs, news, other people's summaries). **We return proof**: the official line, quoted and dated, applied to the user's exact claim or charge.
- **Cost of the problem:** lost money (overcharges), bad decisions (fake cures, scam schemes), and declining trust.

## 4. Who it's for (India first)
| Persona | Situation | What they submit | What they need |
|---|---|---|---|
| **Patient / caregiver** | Bought medicines; the bill feels high | Photo of a pharmacy bill | "Was I overcharged? By how much? Is there a cheaper official option? How do I complain?" |
| **Family-group member** | Got a forward: "Govt giving ₹5,000 to all women, apply here" or "this herb cures diabetes" | Pasted text / screenshot | "Is this real? What does the official source say?" |
| **Video viewer** | Watching a finance influencer or a 4-hour parliamentary/congressional hearing | YouTube link | "Which claims are false? Is *this specific thing* they said true?" |
| **Insurance claimant** (later phase) | Claim settled with deductions | Settlement letter photo + policy | "Is each deduction allowed by IRDAI rules and my policy?" |

**Default region is India.** The region is auto-detected from the content (₹, GSTIN, pincode) and from the user's location. India is the only region with price data in v1, and we say so honestly for other regions.

## 5. The experience

### 5.1 Shape: search-style entry, conversational follow-up

> ⚠️ **Superseded by D-025:** the UI is a **chat thread (ChatGPT/Perplexity style)**. Answers appear inline as verdict cards with numbered citations, an evidence map, a sources panel and a "How we checked" trace. See [ENGINE.md §8](ENGINE.md) and [BUILD-3H.md §4A](BUILD-3H.md). The card contents below still apply.
The founder calls it a **search engine**; earlier discussion called it a **chatbot**. Both are true:
- **Entry = one search box** that accepts a photo, a PDF, pasted text, or a link. It submits like a search.
- **Result = an answer page** of result cards (one per claim or per bill line), each with a verdict, a quoted dated source and a next step.
- **Follow-up = chat under the results:** "Is the thing he said at 1:20:00 about inflation true?", "why is this misleading?", "draft the complaint".

```
┌──────────────────────────────────────────────────────────────┐
│  🔍  Paste a link, a message, or drop a photo…      [Check]  │
└──────────────────────────────────────────────────────────────┘
 Results for: "Pharmacy bill — Apollo, Pune (12 Dec 2026)"
 ┌────────────────────────────────────────────────────────────┐
 │ 🔴 OVERCHARGED  Paracetamol 650 mg tab ×15                 │
 │ You paid ₹2.10/tab · Official ceiling ₹1.62/tab (+GST)     │
 │ "Ceiling price … ₹1.62 per tablet" — NPPA S.O. xxxx, 2025  │
 │ You were overcharged ₹6.30                                 │
 │ Next step: ask for a refund; if refused  [Draft complaint] │
 │ Cheaper official option: Jan Aushadhi ₹0.62/tab            │
 ├────────────────────────────────────────────────────────────┤
 │ 🟢 FAIR  Pantoprazole 40 mg ×10 · within ceiling           │
 ├────────────────────────────────────────────────────────────┤
 │ ⚪ CANNOT VERIFY  "Herbal syrup XYZ" · no official price    │
 └────────────────────────────────────────────────────────────┘
 [Share result]  ·  Total overcharges found so far: ₹146
 💬 Ask about this result…
```
(Illustrative numbers only.)

### 5.2 The five verdicts (user-facing vocabulary; never invent others)
| Verdict | Meaning | Used for |
|---|---|---|
| **TRUE** | Official primary source(s) confirm it | claims |
| **FALSE** | Official primary source(s) contradict it | claims |
| **MISLEADING** | Partly true, missing context, or official sources conflict | claims |
| **OVERCHARGED** | Charged above the official ceiling price, above MRP, or at a wrong tax rate | bill lines (later: insurance deductions not allowed) |
| **CANNOT VERIFY** | No official primary source found, or the evidence is too weak. **We say so; we never guess.** | both |

Bill lines that pass are shown as **FAIR** (the "true" of charges). A line that is legal but pricier than typical gets FAIR plus a tip ("typical price is ₹X; a cheaper official option exists").

### 5.3 Every result has exactly three parts
1. **Verdict** (one of the above) and a confidence.
2. **Evidence:** the official source **quoted verbatim, with its date** and a link. There is no verdict without it, except CANNOT VERIFY, which explains what was searched.
3. **Next step:** one clear action, e.g. "Ask the pharmacy for a ₹6.30 refund; if refused, file a complaint with NPPA (Pharma Jan Samadhan)", or "Don't share this forward; the official PIB notice says…", or "No action needed".

## 6. Walk-through scenarios (these are the demo stories)
1. **Pharmacy bill.**
   1. The user photographs a bill and the engine reads every line (Textract).
   2. Each medicine is matched to its official record and checked three ways: (a) NPPA ceiling price, (b) MRP, (c) the correct GST rate.
   3. One line is above the ceiling → **OVERCHARGED by ₹X**, quoting the NPPA notification and its date.
   4. The user sees the Jan Aushadhi alternative and gets a draft complaint for the right authority. The total overcharge is added to their tracker.
2. **Forwarded message.** "Government is giving free ₹5,000 to every woman, register at this link." The engine finds no such scheme on official government sites and finds a PIB Fact Check debunk → **FALSE**, with the PIB quote and date. Next step: "Don't click the link; report it."
3. **4-hour hearing.**
   1. The user pastes a YouTube link. The engine uses captions (free), filters about 2,000 sentences down to about 200 checkable ones without any LLM, and verifies the top 25.
   2. The result says: 2 FALSE, 1 MISLEADING, 22 TRUE/CANNOT VERIFY, plus "180 more statements not checked; ask about any".
   3. The user asks about one at 2:13:40. It gets checked on demand, with a timestamp link.
4. **No official source.** "Drinking hot water cures COVID" → official WHO guidance found → **FALSE**. Whereas "Brand X syrup is the best in India" → no official source can settle it → **CANNOT VERIFY** ("this is an opinion or no official data exists").
5. **Wrong region.** A US user uploads a US pharmacy receipt → "We can't check prices for the United States yet", **not** a comparison against Indian prices.

## 7. Product principles (non-negotiable; agents must enforce these in code review)
1. **Official primary sources only decide verdicts.** These are government, regulator, statute/gazette, official statistics, international health bodies (WHO), and, for scientific claims only, peer-reviewed primary research (lower weight). Fact-checker sites, Wikipedia and news are **leads and context only**: they can help *find* the official source, and the UI may show them as "other fact-checkers say", but they **never count toward a verdict**. (DECISIONS D-004)
2. **The LLM never decides.** LLMs only read and extract (claims, line items, evidence stance), and every LLM-produced quote is verified against the source text in code. The verdict is computed by our deterministic scorer; price verdicts are pure arithmetic against official data. (D-002)
3. **"Cannot verify" is a correct answer.** It's better than a confident guess. We track how often we say it and keep it honest.
4. **Quote + date + link for every verdict.** No exceptions.
5. **Always a next step.** It comes from rules and templates, not free LLM text.
6. **We verify; we don't advise.** No medical, legal or investment advice. Health results carry "This is not medical advice; consult a doctor." Complaints are *drafts* the user chooses to send.
7. **Cost discipline:** never transcribe twice, never feed whole transcripts to an LLM, check the most important claims first, cache everything, and enforce hard caps per job. (D-005)
8. **Privacy:** bill photos contain names, phone numbers and doctors. Redact them before storing or sending them to any model. Don't log bill text. Auto-delete uploads after 7 days. Shared results are PII-free.
9. **Honest about coverage:** India-only price data in v1, and we say so. English-only content in v1.
10. **Reliable from day one:** every failure degrades to CANNOT VERIFY or a friendly error, never a crash or a wrong verdict.

## 8. Scope and phasing
Owner letters: A = Platform, B = Ingestion & Funnel, C = Verification & Pricing (see [team/](team/)).

### v1: Hackathon MUST (the demo depends on these)
| Feature | Owner(s) |
|---|---|
| Single search box: photo / PDF / pasted text / YouTube link / audio file | A (UI), B (ingest) |
| Video and long-video claim checking with the cost funnel, top claims first | B, C |
| Forwarded-message / pasted-text checking | A, B (text → segments), C |
| Ask about any statement (on-demand check, with timestamp) | A, B (search), C |
| Pharmacy bill check, **every line**: NPPA ceiling, MRP, **GST rate** | B (OCR + data), C (rules) |
| Five-verdict result cards with a quoted, dated official source | C (verdict), A (cards) |
| Next step on every result | C (code), A (render) |
| Hosting entirely on AWS (see ARCHITECTURE §17) | A leads; each owns their stack |

### v1: SHOULD (build after the MUSTs work end to end)
| Feature | Owner(s) |
|---|---|
| **Lower-cost official alternative** (Jan Aushadhi generic) | B (data), C (match), A (UI) |
| **Complaint draft for the correct authority** (template + filled facts) | C (which authority, from rules), A (draft + UI) |
| **Shareable result link** (public, read-only, PII-free) | A |

### v1: COULD (stretch)
| Feature | Owner(s) |
|---|---|
| **Overcharge & savings tracker** over time ("₹146 overcharges found; ₹40 recovered", where the user marks refunds) | A |
| Hindi / Hinglish videos | B (Transcribe `hi-IN`), C (prompts) |

### LATER (designed for, not built in the hackathon)
- **Insurance decisions:** each deduction checked against IRDAI regulations and the user's policy terms. Sketch in §10.
- **Other bills:** hospital bills (package rates, CGHS rates), electricity tariffs, other GST-rated services.
- **Other regions' price data** (the PriceSource adapter pattern is already in the design).
- Browser extension / WhatsApp bot entry points.
- A trained claim-verification model replacing the LLM stance labeler.

## 9. The value-add features in detail

### 9.1 Lower-cost official alternatives
For a matched medicine (same generic + strength + form), show the **Jan Aushadhi (PMBJP)** product price per unit and the saving. Wording: "official lower-cost option", never "switch to this" (no medical advice).

### 9.2 Complaints prepared for the correct authority
C's rules choose the authority; A renders a pre-filled draft the user can copy, download or share. **Every authority, portal and URL must be confirmed before the demo; this table is a starting point.**

| Finding | Authority / channel (India) |
|---|---|
| Price above NPPA ceiling | NPPA, via the **Pharma Jan Samadhan** grievance portal |
| Sold above MRP | the state **Legal Metrology** department; **National Consumer Helpline** (1915 / consumerhelpline.gov.in) |
| Wrong GST charged | the GST grievance channels of CBIC / the GST portal |
| Consumer dispute (refund refused) | National Consumer Helpline; **e-Daakhil** (consumer commission e-filing) |
| Fake government-scheme forward | **PIB Fact Check**, and report it on the platform |
| Investment claims by unregistered advisers | **SEBI** (SCORES for registered intermediaries) |
| Insurance deduction (later) | the insurer's grievance officer, then IRDAI **Bima Bharosa**, then the Insurance Ombudsman |

A draft contains: what was bought or said, the date, the place (pharmacy name and city from the bill), the official rule quoted with its date, the amount, and what the user requests (a refund or action). There is no patient PII unless the user adds it.

### 9.3 Shareable results
`Share` creates an unguessable public link to a read-only snapshot: verdicts, sources and next steps. Patient data is already redacted. The pharmacy name is hidden in shared views by default (it avoids defamation risk), with an option to show it. Share pages carry the date checked and "based on official sources as of <date>".

### 9.4 Overcharge & savings tracker
Every OVERCHARGED finding adds `overcharge_amount` to the user's ledger. The user can mark a finding "refunded", which moves it to "recovered". A profile shows "found" vs "recovered" over time. Wording: "found", not "saved", unless the user marks it recovered.

## 10. Insurance (LATER): design sketch so v1 doesn't block it
- **Inputs:** a photo or PDF of the settlement letter (Textract AnalyzeExpense/AnalyzeDocument) **plus** the policy wording PDF.
- **Each deduction line → rules:**
  - (a) **IRDAI regulations** (e.g. the list of non-payable items, room-rent proportionate deduction rules), stored as structured official rules with citations
  - (b) **the policy's own terms**, retrieved from the uploaded policy (indexed like transcripts)
- **Verdict per deduction:** ALLOWED / OVERCHARGED (deduction not permitted) / CANNOT VERIFY.
- **Fit with v1:** it uses the same `PriceFinding`-style contract (generalized as `ChargeFinding`), the same next-step and complaint machinery, and the same official-source rule. Nothing in v1 should hard-code "medicine only" into shared contracts, so name things `charge`, `line`, `rule` where possible.

## 11. Official source catalogue (allowlist starting point; C owns `config/source_weights.json`)
| Area | Official primary sources (India first) |
|---|---|
| Medicine prices | **NPPA** (ceiling prices, DPCO 2013 notifications), **PMBJP/Jan Aushadhi** product list |
| Medicine approval/safety | **CDSCO**, **MoHFW**, **ICMR**, **WHO** |
| Tax on bills | **CBIC** GST rate notifications / GST Council decisions |
| Government schemes & official claims | **PIB** (including PIB Fact Check), ministry websites (`*.gov.in`, `*.nic.in`), **India Code** (Acts), **eGazette** |
| Economy & statistics | **MoSPI**, **RBI**, **data.gov.in**, Census, **SEBI** (investment rules/registrations) |
| Insurance (later) | **IRDAI** regulations & circulars |
| Global facts | WHO, UN agencies, official national statistics offices and government domains of the relevant country (`*.gov`) |
| Scientific claims | peer-reviewed primary research via **PubMed** (lower weight than official bodies) |
| Context only (never decide) | IFCN fact-checkers (via the Google Fact Check API), Wikipedia, news wires |

> ⚠️ **Data freshness:** official numbers change. E.g. GST rates on many medicines were revised in **September 2025** (most moved from 12% to 5%, some to nil). **Never hard-code rates or prices.** Load them from the official notification with an `as_of` date, and confirm the current figures before the demo.

## 12. Glossary
- **Claim:** one atomic, checkable factual statement ("India's unemployment rate was 8% in 2024").
- **Checkworthy:** a sentence likely to contain a checkable claim (numbers, named entities, statistics), scored by B's rule filter without an LLM.
- **Evidence:** a snippet from a source page, with URL, domain, date and tier.
- **Stance:** whether evidence SUPPORTS, REFUTES or says NOT_ENOUGH_INFO about a claim. Labelled by a cheap LLM, then checked by code.
- **Tier:** the reliability class of a source domain. Only official primary tiers count toward verdicts.
- **Scorer:** our deterministic function that turns stances and tiers into a verdict + confidence (ARCHITECTURE §8.5).
- **source_key:** the global identity of an input (`yt:<videoId>`, `sha256:<file hash>`, `txt:<hash>`), used so we never process the same thing twice.
- **MRP:** the Maximum Retail Price printed on Indian packs; selling above it is not allowed.
- **NPPA / DPCO 2013 / ceiling price:** India's drug-price regulator. Under the Drug Price Control Order it fixes the maximum (ceiling) price for scheduled (NLEM) formulations.
- **Scheduled formulation:** a medicine on the National List of Essential Medicines, so price-controlled.
- **Jan Aushadhi / PMBJP:** the government scheme selling quality generics at low prices.
- **GST:** Goods and Services Tax; medicines have official rates set by notification.
- **Next step:** the rule-generated action shown with each result.
- **Cost funnel:** B's pipeline that shrinks long transcripts cheaply before any LLM sees them.

## 13. What success looks like
**At the hackathon demo:**
1. A bill photo gives a correct OVERCHARGED with an NPPA quote and a ₹ amount, in under 20 s.
2. A forward gives FALSE with an official quote.
3. A 4-hour hearing is scanned with a visible cost badge of cents. Asking about an unflagged statement gives a cited verdict with a timestamp.
4. A CANNOT VERIFY case is shown proudly ("we don't guess").
5. The judges see the AWS architecture and the "LLM never decides" story.

**Metrics we report:**
- accuracy on our labelled set (non-CANNOT-VERIFY answers)
- CANNOT VERIFY rate
- cost per check
- p50 latency
- % of verdicts with a verified quote (target 100%)

## 14. Anti-goals (a failure even if it "works")
- A verdict without an official quoted source.
- An LLM opinion presented as a fact-check.
- Indian prices applied to a non-Indian bill.
- Storing or showing patient PII.
- Medical, legal or investment advice.
- Surprise AWS bills (every job is capped).

## 15. Context & constraints
- **Hackathon.** **Three builders**, each working with their own AI coding agent. The work is split so they don't collide: see [team/00-overview.md](team/00-overview.md) for folder ownership and the rules for changing shared files.
- **Web first, Android immediately after.** The app is built once in Expo (React Native) so the same code ships as the website and as an Android app (D-017). On Android, the key entry point will be **"Share to Fact Checker"**: share a WhatsApp forward, a YouTube link or a bill photo straight into the app.
- **AWS is mandatory** for hosting and AI services. Everything runs on AWS (ARCHITECTURE §17).
- **Reliable from day one** despite the short timeline: fewer features done properly beats many done badly.

## 16. Document map
| Doc | Answers |
|---|---|
| `docs/PRODUCT.md` (this) | What and why |
| `docs/ARCHITECTURE.md` | How (components, contracts, data, AWS) |
| `docs/DECISIONS.md` | What we decided, when, and why; append new decisions there |
| `docs/team/00-overview.md` | Ownership, conventions, checkpoints, AWS account rules |
| `docs/team/A-platform.md`, `B-ingestion-funnel.md`, `C-verification-pricing.md` | Each person's exact job |
| `AGENTS.md` / `CLAUDE.md` | Instructions every AI coding agent must follow |
