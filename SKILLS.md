# Hackathon skill stack for Claude Code

The skills, plugins and MCP servers we use, ranked. Install the S+ tier and you have the same setup.

## Quick install (one command)

```bash
git clone https://github.com/Tachyon-Teamm/Fact.git && cd Fact
bash install-skills.sh          # S+ tier + our team skills
bash install-skills.sh --all    # also the A tier
```

Then **restart Claude Code** and run `/plugin` to confirm everything is enabled.

### Prerequisites

- Claude Code (`claude` on your PATH)
- Node 18+ (for `npx`)
- Python 3 + pip (only for graphify)

---

## Picked for this project (Fact: the verified-facts search engine)

`memo.md` describes a pipeline: read a bill photo, message or video link → pull out each claim or charge → fetch the **official primary source** → give a verdict with a quoted, dated source. These are the tools for each step:

| Step in the product | Tool | Notes |
|---|---|---|
| Fetch official pages (price lists, tax rates, regulator rules) as clean text | **firecrawl** plugin (scrape, crawl, search, extract) | Needs `FIRECRAWL_API_KEY` from firecrawl.dev |
| Find the primary source | **exa** skills + **keenable-web-search** (A tier) | Exa needs an API key; Keenable is free |
| Call Claude for claim extraction and verdicts | built-in `claude-api` skill | Loads on its own when you write Anthropic SDK code |
| Prove the verdicts are right (true / false / misleading / overcharged / unverifiable) | **deepeval** plugin | Build a test set of known bills and claims, and fail the build if accuracy drops |
| Build features end to end | **feature-dev** + superpowers | Explores the code, designs the change, builds it, reviews it |
| Commit, push, open a PR in one step | **commit-commands** | `/commit`, `/commit-push-pr` |
| Get hooks and automations suggested for this repo | **claude-code-setup** | Run once when the code exists |
| Bill and insurance UI people trust | taste-skill / frontend-design + ui-ux-pro-max | One main design skill per task |
| Check the real app works | Playwright MCP + `webapp-testing` | Already in `.mcp.json` |

### Auto-setup when you open this repo

This repo ships `.claude/settings.json` (it enables the plugins and adds their marketplaces) and `.mcp.json` (Playwright, Chrome DevTools, Context7). Open the folder in Claude Code and accept the trust prompt: it offers to install the plugins and asks you to approve the MCP servers. `install-skills.sh` covers everything else (standalone skills, graphify, our team skills).

## S+ tier: install these

### Plugins (each bundles many skills)

| Plugin | What it gives you | Manual install (inside Claude Code) |
|---|---|---|
| **superpowers** | The core loop: brainstorm → write plan → subagent-driven build → TDD → systematic debugging → verify before "done". Also parallel agents and git worktrees. | `/plugin install superpowers@claude-plugins-official` |
| **agent-skills** (Addy Osmani) | Engineering playbook: specs, task breakdown, API design, security hardening, performance, CI/CD, shipping. Also code-reviewer, security-auditor and test-engineer agents. | `/plugin marketplace add addyosmani/agent-skills` then `/plugin install agent-skills@addy-agent-skills` |
| **mattpocock-skills** | Turns a vague idea into a sharp spec fast (`grilling`, `prototype`, `tdd`, `code-review`, `domain-modeling`). | `/plugin install mattpocock-skills@claude-plugins-official` |
| **frontend-design** | UI that doesn't look templated. | `/plugin install frontend-design@claude-plugins-official` |
| **taste-skill** | Art direction plus a real-browser check that kills "AI-looking" pages. | `/plugin marketplace add Leonxlnx/taste-skill` then `/plugin install taste-skill@taste-skill` |
| **claude-security** + **security-guidance** | Security scan and safe-coding hints before demo day. | `/plugin install claude-security@claude-plugins-official` and `/plugin install security-guidance@claude-plugins-official` |
| **typescript-lsp**, **pyright-lsp** | Real type errors and go-to-definition for the agent. | `/plugin install typescript-lsp@claude-plugins-official` (and `pyright-lsp@…`) |
| **feature-dev**, **commit-commands**, **claude-code-setup** | Anthropic's feature workflow, one-step commit / push / PR, and automation suggestions for a repo. | `/plugin install feature-dev@claude-plugins-official` (same for the other two) |
| **firecrawl**, **deepeval** | Scrape official sources; evaluate LLM answers. | `/plugin install firecrawl@claude-plugins-official`, `/plugin install deepeval@claude-plugins-official` |
| **autoharness** | Learns new skills from your own sessions, so the agent gets better at *your* project over time. | `/plugin marketplace add tigerless-labs/autoharness` then `/plugin install autoharness@autoharness` |

### Standalone skills

| Skill | What it does | Install (terminal) |
|---|---|---|
| **ui-ux-pro-max** | Design system brain: palettes, font pairings, UX rules, per-stack guidance. | `npx skills add nextlevelbuilder/ui-ux-pro-max-skill -g` |
| **webapp-testing** | Playwright checks of the real running page, with screenshots and logs. | `npx skills add anthropics/skills -g -s webapp-testing` |
| **graphify** | Builds a knowledge graph of the codebase, so new agents get oriented in seconds. Trigger with `/graphify`. | `pip install graphifyy` |

### MCP servers

| Server | Why | Install (terminal) |
|---|---|---|
| **playwright** | The agent drives a real browser to test the app. | `claude mcp add -s user playwright -- npx @playwright/mcp@latest` |
| **chrome-devtools** | Console, network, Lighthouse and performance traces. | `claude mcp add -s user chrome-devtools -- npx chrome-devtools-mcp@latest` |
| **context7** | Up-to-date library docs, so the agent stops writing outdated APIs. | `claude mcp add -s user --transport http context7 https://mcp.context7.com/mcp` |

### Team skills (in this repo, `skills/`)

Written from our own sessions. The script copies them into `~/.claude/skills/`; to do it by hand, run `cp -R skills/* ~/.claude/skills/`.

| Skill | When it fires |
|---|---|
| `parallel-audit-teams` | Running a swarm of subagents: scout → parallel read-only lanes → one merged, ranked report. |
| `completion-claim-audit` | "Did you do this?" It answers with a checked Done / Partly / Not done for each ask. |
| `first-principles-feature-check` | Before adding a login, account or extra step: do users actually need it? |
| `session-handoff` | Handing work to a fresh session or a teammate without losing state. |
| `third-party-skill-install-vetting` | Before installing any random skill: preview it, check its scanner ratings, read its scripts. |

---

## How to go 10x: the orchestration workflow

1. **Shape it:** `superpowers:brainstorming` (and `mattpocock-skills:grilling` if the idea is fuzzy).
2. **Plan it:** `superpowers:writing-plans` turns the plan into small, independent tasks.
3. **Build in parallel:** `superpowers:subagent-driven-development` or `dispatching-parallel-agents`, with each agent in its own git worktree (`superpowers:using-git-worktrees`). Use `parallel-audit-teams` for big audits.
4. **Check it for real:** `webapp-testing` or the Playwright MCP against the running app, then `superpowers:verification-before-completion`.
5. **Review:** `/code-review`, then `/simplify` (built into Claude Code).

Built-in extras, no install needed: `/loop` (repeat a task), `/schedule` (cloud cron agents), `/fewer-permission-prompts` (fewer approval clicks, so agents don't stall).

---

## A tier: install when the project needs it

| Need | Install |
|---|---|
| Cut scope or bloat under time pressure | `/plugin marketplace add DietrichGebert/ponytail` then `/plugin install ponytail@ponytail` |
| Web, company and competitor research (needs an Exa API key) | `npx skills add exa-labs/agent-skills -g` |
| Free web search skill | `npx skills add keenableai/keenable-mcp -g` |
| Deep research reports | `npx skills add Weizhena/Deep-Research-skills -g` |
| Google Stitch → React / shadcn / Remotion | `npx skills add google-labs-code/stitch-skills -g` |
| Anti-AI-slop UI lint | `npx skills add Nutlope/hallmark -g` |

Docs, PDFs, slides and spreadsheets: already built into Claude, nothing to install.

## Skip

- **Duplicate design skills.** Use one main design skill (taste-skill *or* frontend-design) per task. Every extra skill costs context on every turn.
- **Niche skills:** IEEE paper formatting, SwiftUI/iOS simulator, Hugging Face model training, `.docx` report review.
- **`caveman`:** it only changes how Claude writes its replies.

## Safety note

Skills and plugins run with your full permissions. Before installing anything not on this list, skim its `SKILL.md` and `scripts/` folder (the `third-party-skill-install-vetting` skill walks you through it). To undo a standalone skill: `npx skills remove <name> -g`. To undo a plugin: `/plugin uninstall <name>`.
