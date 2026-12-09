# AGENTS.md: Instructions for Every AI Coding Agent on This Repo

This repo is built by **three people, each working with their own AI agent**. Follow these instructions exactly, so the three of you don't collide.

## 1. Before you write any code
0. **Tonight: read `docs/tasks/README.md`, then ONLY your own task file (`docs/tasks/A.md`, `B.md` or `C.md`). Ownership and git rules there override everything below.**
1. Read, in order:
   1. `docs/BUILD-3H.md` and `docs/ENGINE.md` (the hackathon build; these override ARCHITECTURE.md where they conflict, D-031)
   2. `docs/PRODUCT.md` (what & why)
   3. `docs/ARCHITECTURE.md` (the full design, post-hackathon)
   4. `docs/DECISIONS.md` (what's decided)
   5. `docs/team/00-overview.md` (ownership & rules)
2. **Ask your human which workstream they are: A (Platform), B (Ingestion & Funnel) or C (Verification & Pricing)**, unless they've already said. Then read their brief in `docs/team/`.
3. Make sure the team skills are installed (`skills/` → `~/.claude/skills`; see `SKILLS.md`, or run `bash install-skills.sh`).
4. Work only inside that workstream's **owned paths** (overview §3, `.github/CODEOWNERS`). If you need a change elsewhere, stop and tell your human to coordinate with the owner.

## 2. Product rules you must never break
- **AI reads and labels; code checks every quote and decides** (D-019). LLMs only extract claims (with a verified input span, D-028) and label evidence stance. Code verifies every quote verbatim, `backend/verify/scorer.py` decides, and charge checks are pure arithmetic.
- **No LLM-written text in answers** (D-020): templates only, plus a "How we checked" trace on every verdict (D-023).
- **Only official primary sources count toward verdicts** (tiers T1/T1b). Fact-checkers, Wikipedia and news are context only (weight 0).
- **Verdicts:** `TRUE | FALSE | MISLEADING | CANNOT_VERIFY` for claims; `OVERCHARGED | FAIR | CANNOT_VERIFY` for bill lines. Don't invent others.
- **Every verdict has a quoted, dated source**; every result has a `NextStep{code, params}`.
- **No PII:** redact bills before storing or calling a model; never log bill text.
- **Nothing is hard-coded:** thresholds, prices, tax rates, model IDs, limits and URLs belong in `config/*.json` or `reference/` data with `as_of`.
- **Cost:** call Bedrock only via `backend/common/bedrock.py`. Never send whole transcripts to an LLM. Respect `config/limits.json`.
- **Front end (D-032):** Vite + React + TypeScript + Tailwind + shadcn/ui, responsive from 360 px phones to desktop. (The Expo/React Native rule in D-017 is superseded for the hackathon.)
- **AWS only** for hosting (`us-east-1`), with infrastructure in CDK (Python). Each workstream edits only its own stack file.

## 3. Contracts
- `backend/common/models.py` is the shared contract (ARCHITECTURE §9). **Do not change it in a feature PR.** Contract changes are separate `contract:` PRs approved by all three.
- TypeScript types in `frontend/src/api/types.gen.ts` are generated (`make types`). Never edit them by hand.
- Build against other workstreams through their `stub.py` and the fixtures in `tests/fixtures/` until their real code lands (`USE_STUBS=true`).

## 4. Conventions
- **Python 3.12:** ruff + black, type hints, pytest. AWS clients via `backend/common/aws.py`. Typed errors from `backend/common/errors.py`. Structured JSON logs.
- **TypeScript:** strict mode, ESLint + Prettier, one API client in `frontend/src/api/`. Types mirror `backend/common/models.py` in `frontend/src/api/types.ts`.
- **Branches:** `a/…`, `b/…`, `c/…`. Small PRs; CI must pass. Commit style: `feat(area): …`, `fix(area): …`, `contract: …`.
- **AWS:** deploy only to your human's dev env (`cdk deploy --all -c env=dev-<a|b|c>`). **Never deploy `demo` by hand.** Resource names are `fc-<env>-…`.
- **Tests:** add unit tests with every change. Scorer and charge-check tests must run offline.

## 5. When unsure
If the answer isn't in the docs and the question touches a contract, another workstream, product behaviour or cost, **stop and ask your human**. Afterwards, record the outcome as a new row in `docs/DECISIONS.md`. Don't decide shared matters silently.
