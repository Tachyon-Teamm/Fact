## What & why
<!-- One or two lines. Link the brief task, e.g. "B-ingestion-funnel.md Phase 3 task 14". -->

## Workstream
- [ ] A Platform  - [ ] B Ingestion & Funnel  - [ ] C Verification & Pricing

## Checklist
- [ ] Only touches paths my workstream owns (or the owner is tagged)
- [ ] Does **not** change `backend/common/models.py` (contract changes go in a separate `contract:` PR)
- [ ] No hard-coded thresholds, prices, tax rates, model IDs or URLs (they're in `config/` or `reference/`)
- [ ] The LLM does not decide any verdict; quotes are verified in code
- [ ] No PII stored or logged
- [ ] Front end: React Native primitives only; checked on web **and** Android (if UI changed)
- [ ] Tests added/updated; CI green; `cdk synth` passes
- [ ] DECISIONS.md updated if a shared decision was made
