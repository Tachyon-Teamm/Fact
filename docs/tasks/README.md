# Tonight's tasks: A, B and C build in parallel without blocking each other

> **Agents: read this file, then ONLY your own file:** [A.md](A.md) · [B.md](B.md) · [C.md](C.md).
> Background, only when your task points to it: [../ENGINE.md](../ENGINE.md) (how the engine works) and [../BUILD-3H.md](../BUILD-3H.md) (scope and stack).

## Who is who
| Role | Builds | Person |
|---|---|---|
| **A** | The app the judge sees (chat UI), the API, AWS deploy, share and complaint | _pick one_ |
| **B** | The search engine (Official Corpus + index), reading every input type, bill reading, official price data | **Rupesh** |
| **C** | The fact-check engine: claims, web search, rerank, stance, quote checks, scorer, bill rules, eval | _pick one_ |

## Why nobody waits for anyone
1. **The contract is already on `main`:** `backend/common/models.py` (every data shape) + `tests/fixtures/*.json` (sample outputs).
2. **Every function one person needs from another already exists as a working placeholder ("stub")** that returns sample data:

| Function | File | Owner replaces it | Used by |
|---|---|---|---|
| `read_input(req) -> InputText` | `backend/ingest/api.py` | B | C |
| `search_corpus(query, k=30) -> list[Passage]` | `backend/search/api.py` | B | C |
| `parse_bill(req) -> (BillMeta, list[BillLineItem])` | `backend/bills/api.py` | B | C |
| `run_check(req, report) -> CheckResult` | `backend/pipeline/api.py` | C | A |

3. You build against the stub today. When the owner pushes the real body, your code picks it up with no change, because the **signature never changes** (`tests/contract/` enforces it).

## Ownership: edit ONLY your paths
| | Owns (create and edit freely) |
|---|---|
| **A** | `frontend/**`, `backend/api/**`, `infra/**`, `config/limits.json`, `config/next_steps.json`, `config/models.json`, `requirements/a.txt`, `tests/api/**` |
| **B** | `backend/ingest/**`, `backend/search/**`, `backend/bills/**`, `data/**`, `requirements/b.txt`, `tests/ingest/**`, `tests/search/**`, `tests/bills/**` |
| **C** | `backend/pipeline/**`, `backend/verify/**`, `backend/price/**`, `prompts/**`, `eval/**`, `config/engine.json`, `config/scorer.json`, `config/source_weights.json`, `requirements/c.txt`, `tests/verify/**`, `tests/price/**`, `tests/pipeline/**` |
| **Frozen** | `backend/common/**`, `tests/contract/**`, `tests/fixtures/**`, `requirements.txt`, `requirements/common.txt`, `pyproject.toml`, `docs/**` except your own task file. A change needs a `contract:` commit agreed by all three. |

Need a helper that someone else owns? Write your own small one inside your folder. Duplication is cheaper than a merge conflict tonight.

## Git rules (everyone pushes straight to `main`)
```bash
git pull --rebase origin main                    # before every push
.venv/bin/python -m pytest -q tests/contract     # must pass
git add <only your paths>                        # never git add -A / git add .
git commit -m "feat(search): …"                  # scopes: app, api, infra, ingest, search, bills, verify, price, pipeline, eval
git push origin main
```
Because nobody edits the same file, `pull --rebase` never conflicts. Push small and often (every 20–30 minutes).

## Setup (each person, 3 minutes)
```bash
git pull origin main
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q          # 5 contract tests pass on stubs
aws sso login --profile factcheck      # or your AWS credentials; region us-east-1
```

## Minute 0: unblock AWS (A does this first, about 10 minutes)
In the Bedrock console, `us-east-1` → Model access, enable:
- the cheapest available **Claude Haiku**
- **Titan Text Embeddings V2**
- **Cohere Rerank 3.5**

Then give B and C AWS access (an Identity Center user each, or a shared dev role). Put the Exa and Google Fact Check keys in `.env` for local work (never commit them).
**Until then, B and C start with their tasks that need no AWS.** Each plan orders tasks that way.

## Checkpoints (look up from your work and check)
| Time | Done when |
|---|---|
| 0:30 | A: the UI renders `tests/fixtures/job_done_claims.json`. B: corpus crawl running. C: scorer tests pass |
| 1:30 | Typing a claim in the UI → real `run_check` → a verdict with a verified official quote |
| 2:15 | Forward, screenshot, URL, YouTube and bill photo all work end to end on the deployed URL |
| 2:45 | Eval: 0 TRUE on known-false claims; a teammate playing judge tries 10 unseen claims |
| 3:00 | Demo URL works on a laptop and a phone |

## Skills every agent uses
- `superpowers:test-driven-development`: write the test first for every task.
- `superpowers:dispatching-parallel-agents` / `superpowers:subagent-driven-development`: run your tasks in 2–3 parallel lanes.
- `superpowers:verification-before-completion`: show the passing command output before saying "done".
- `completion-claim-audit`: when asked "is it done?", answer with Done / Partly / Not done for each task.
