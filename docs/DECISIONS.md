# DECISIONS.md: Decision Log

> Append-only. Each entry: **ID · date · decision · why · owner · status**. To change a decision, add a new entry that supersedes the old one (never delete). Agents: if your work needs a decision that isn't here, **stop and ask your human** rather than deciding silently on a shared matter.

| ID | Date | Decision | Why | Owner | Status |
|---|---|---|---|---|---|
| D-001 | 2026-12-10 | **Hackathon build on AWS, 3 people**, each with their own AI agent; work split into 3 workstreams (A Platform, B Ingestion & Funnel, C Verification & Pricing) with folder ownership. | AWS is mandatory; avoid code collisions | Team | Accepted |
| D-002 | 2026-12-10 | **The LLM never decides a verdict.** LLMs extract claims, line items and evidence stance; code verifies quotes; a deterministic scorer decides; price checks are pure code. | Founder: "not a wrapper"; explainable; testable | C | Accepted |
| D-003 | 2026-12-10 | **Search-style entry + conversational follow-up.** One box accepts photo, PDF, text or link; results are cards; chat below for "is this specific statement true?". | Pitch says "search engine"; earlier brief said "chatbot"; both needs are met | A | Accepted |
| D-004 | 2026-12-10 | **Only official primary sources count toward verdicts.** Fact-checkers, Wikipedia and news are leads and context only (weight 0 in the scorer). Peer-reviewed research counts at lower weight, for scientific claims only. | Pitch: "answers based only on official primary sources"; "returns proof, not opinions" | C | Accepted. Expect a higher CANNOT VERIFY rate; that's intended |
| D-005 | 2026-12-10 | **Cost funnel for long content:** captions first, then Transcribe; a rule-based checkworthiness filter (no LLM); dedupe; check the top 25 automatically; index the rest for on-demand questions; cache by `source_key`; hard caps per job. | A 4 h video must cost cents, not dollars | B | Accepted |
| D-006 | 2026-12-10 | **Five user verdicts:** TRUE, FALSE, MISLEADING, OVERCHARGED, CANNOT_VERIFY (bill lines that pass = FAIR). The internal label `UNVERIFIED` is renamed `CANNOT_VERIFY` everywhere. | Matches the pitch vocabulary | C, A | Accepted |
| D-007 | 2026-12-10 | **Every result has a next step**, generated from rules/templates (`next_step.code` + params), never free LLM text. | Pitch: "gives a clear next step"; no advice risk | C (codes), A (render) | Accepted |
| D-008 | 2026-12-10 | **Price region:** bill markers first, then viewer location, then India by default. A detected non-India region gets "unsupported", never Indian prices. | Founder: auto-detect, else India | C | Accepted |
| D-009 | 2026-12-10 | **Bills: every line is checked for (a) the NPPA ceiling, (b) MRP, (c) the GST rate.** Rates and prices are loaded from official notifications with `as_of`, never hard-coded. | Pitch: "official price, tax rate or rule"; GST on medicines changed in Sep 2025 | B (data), C (rules) | Accepted |
| D-010 | 2026-12-10 | **v1 scope:** MUST = video/text/bill checks, on-demand ask, verdict cards, next steps. SHOULD = Jan Aushadhi alternative, complaint drafts, share links. COULD = savings tracker, Hindi. LATER = insurance, other bills, other regions. | 3 people, short timeline, reliable over broad | Team | Accepted |
| D-011 | 2026-12-10 | **Contracts generalize beyond medicine** (`charge`, `line`, `rule` naming where possible) so insurance can reuse them later. | Insurance is in the pitch, but later | A | Accepted |
| D-012 | 2026-12-10 | **Hosting entirely on AWS:** frontend (Expo web export, see D-017) on Amplify Hosting; APIs on API Gateway behind CloudFront; compute on Lambda + Step Functions; all infrastructure in CDK (Python). | AWS mandatory; one-command deploys | A | Accepted |
| D-013 | 2026-12-10 | **AWS region `us-east-1`** for all stacks. | Widest availability of Bedrock models, S3 Vectors, Transcribe and Textract; latency to India is acceptable for a demo | A | Accepted. Revisit `ap-south-1` after the hackathon for data residency |
| D-014 | 2026-12-10 | **Vector store = S3 Vectors** (not OpenSearch Serverless). | No fixed monthly minimum | B | Accepted |
| D-015 | 2026-12-10 | **One shared AWS account**, one IAM Identity Center user per teammate, a personal `dev-<a/b/c>` stack prefix each, and a shared `demo` env deployed only from `main` via CI. Cross-stack names go through SSM Parameter Store, not CloudFormation exports. | Avoid deploy collisions and export locks | A | Accepted |
| D-016 | 2026-12-10 | **CI = GitHub Actions** using OIDC to assume an AWS deploy role. The frontend auto-deploys through Amplify's GitHub connection. | Fast to set up; hosting stays on AWS | A | Accepted |
| D-017 | 2026-12-10 | **Front end = Expo (React Native) + TypeScript + Expo Router**, one codebase for **web** (static export on Amplify Hosting) and **Android** (EAS/Gradle build). React Native primitives only; no DOM/CSS/web-only libraries; Expo modules for device features; Amplify JS v6 for Cognito; bearer tokens, not cookies; TS types generated from the pydantic contracts. Supersedes the "React SPA" wording in D-012. | Founder: must port to Android immediately after web | A | Accepted |

## Open decisions (owner decides, then adds a row above)
| Topic | Owner | Deadline |
|---|---|---|
| Web search provider restricted to official domains | C | Checkpoint 2 |
| Cheap Bedrock model (Amazon Nova Micro vs current Claude Haiku), benchmarked on `eval/` | C | Checkpoint 2 |
| MRP dataset source + licence | B | Checkpoint 1 |
| Is a YouTube proxy needed from AWS Lambda? | B | Day 1 |
| Custom domain or the default Amplify URL | A | Checkpoint 5 |
