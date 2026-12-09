# Fact: Verified Facts & Fair Charges

This checks facts.

An **"Is this true?" engine**. Submit a bill photo, a forwarded message or a YouTube link. Every claim or charge is checked against **official primary sources** and returned as **TRUE / FALSE / MISLEADING / OVERCHARGED / CANNOT VERIFY**, with the source quoted and dated and a clear next step. India first.

- **Responsive web app** (Vite + React + Tailwind + shadcn/ui) that works on phones and desktops and installs as a PWA on Android (D-032).
- **Hosted entirely on AWS:** Amplify, Lambda (FastAPI), Bedrock (Claude Haiku, Titan Embeddings, Cohere Rerank), Textract, DynamoDB, S3.
- **Not an LLM wrapper:** AI reads and extracts; our own code decides.

## Start here
| Doc | Purpose |
|---|---|
| **[docs/tasks/](docs/tasks/README.md)** | **Tonight's tasks: README, then your own file: A (app/API/deploy) · B (search engine, Rupesh) · C (fact-check engine)** |
| **[docs/BUILD-3H.md](docs/BUILD-3H.md)** | **Start here for the hackathon: the 3-hour build, who does what** |
| **[docs/ENGINE.md](docs/ENGINE.md)** | **Exactly how search and fact-checking work** |
| [docs/PRODUCT.md](docs/PRODUCT.md) | What we're building and why |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it works |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decision log |
| [docs/team/00-overview.md](docs/team/00-overview.md) | Ownership, conventions, checkpoints |
| [docs/team/](docs/team/) | Per-person briefs: A Platform · B Ingestion & Funnel · C Verification & Pricing |
| [AGENTS.md](AGENTS.md) | Rules for AI coding agents |
| [memo.md](memo.md) | The original product memo |
| [SKILLS.md](SKILLS.md) | The team's Claude Code skill stack; run `bash install-skills.sh` |
| [skills/](skills/) | Team skills (install to `~/.claude/skills`) |

Status: v4 hackathon plan (D-018 to D-031). Build from BUILD-3H.md; ARCHITECTURE.md is the post-hackathon target.
