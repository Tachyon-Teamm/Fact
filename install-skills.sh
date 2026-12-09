#!/usr/bin/env bash
# Installs the hackathon skill stack for Claude Code. See SKILLS.md for what each one does.
# Usage:  bash install-skills.sh          (S+ tier only)
#         bash install-skills.sh --all    (S+ and A tier)
# Safe to re-run: anything already installed is skipped or updated.
set -u

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing '$1'. Install it first (see SKILLS.md > Prerequisites)."; exit 1; }; }
need claude
need npx

step() { echo; echo "==> $*"; }
run()  { "$@" || echo "   (failed, continuing: $*)"; }

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"

# ---------- S+ tier: plugins ----------
step "Marketplaces"
run claude plugin marketplace add anthropics/claude-plugins-official
run claude plugin marketplace add addyosmani/agent-skills
run claude plugin marketplace add Leonxlnx/taste-skill
run claude plugin marketplace add tigerless-labs/autoharness

step "S+ plugins"
for p in \
  superpowers@claude-plugins-official \
  feature-dev@claude-plugins-official \
  commit-commands@claude-plugins-official \
  claude-code-setup@claude-plugins-official \
  firecrawl@claude-plugins-official \
  deepeval@claude-plugins-official \
  mattpocock-skills@claude-plugins-official \
  frontend-design@claude-plugins-official \
  claude-security@claude-plugins-official \
  security-guidance@claude-plugins-official \
  typescript-lsp@claude-plugins-official \
  pyright-lsp@claude-plugins-official \
  agent-skills@addy-agent-skills \
  taste-skill@taste-skill \
  autoharness@autoharness
do
  run claude plugin install "$p"
done

# ---------- S+ tier: standalone skills ----------
step "S+ standalone skills"
run npx --yes skills add nextlevelbuilder/ui-ux-pro-max-skill -g -a claude-code -y
run npx --yes skills add anthropics/skills -g -a claude-code -s webapp-testing -y

step "graphify (codebase knowledge graph)"
if command -v pip3 >/dev/null 2>&1; then run pip3 install --user graphifyy; else echo "   pip3 not found: run 'pip install graphifyy' yourself"; fi

# ---------- S+ tier: MCP servers ----------
step "MCP servers"
run claude mcp add -s user playwright -- npx @playwright/mcp@latest
run claude mcp add -s user chrome-devtools -- npx chrome-devtools-mcp@latest
run claude mcp add -s user --transport http context7 https://mcp.context7.com/mcp

# ---------- Team skills from this repo ----------
step "Team skills from this repo -> ~/.claude/skills"
mkdir -p "$HOME/.claude/skills"
for d in "$REPO_DIR"/skills/*/; do
  name="$(basename "$d")"
  if [ -e "$HOME/.claude/skills/$name" ]; then
    echo "   skip $name (already exists)"
  else
    cp -R "$d" "$HOME/.claude/skills/$name" && echo "   added $name"
  fi
done

# ---------- A tier (optional) ----------
if [ "${1:-}" = "--all" ]; then
  step "A tier"
  run claude plugin marketplace add DietrichGebert/ponytail
  run claude plugin install ponytail@ponytail
  run npx --yes skills add exa-labs/agent-skills -g -a claude-code -y
  run npx --yes skills add keenableai/keenable-mcp -g -a claude-code -y
  run npx --yes skills add Weizhena/Deep-Research-skills -g -a claude-code -y
  run npx --yes skills add google-labs-code/stitch-skills -g -a claude-code -y
  run npx --yes skills add Nutlope/hallmark -g -a claude-code -y
fi

echo
echo "Done. Restart Claude Code so the new skills load, then run /plugin to check."
