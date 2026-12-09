---
name: third-party-skill-install-vetting
description: Use when running npx skills add on a third-party skill.
category: tooling
---

# Third-party skill install vetting

Before a global install of a skill from outside the user's own library, preview it, read its security verdicts, and only then install. Never pass `-y` to skip the prompt on a package you have not reviewed.

1. **Check for an existing copy first.** List `~/.claude/skills` and `~/.agents/skills` and the installed plugins. If a same-name skill exists, say so and ask which copy to keep before installing a second one.
2. **Preview.** Use the CLI's list or dry-run option if it has one (check `npx skills add --help`). Read the skill's SKILL.md and list its `scripts/` and `assets/` files.
3. **Read the security table.** Gen, Socket and Snyk ratings come from the installer. Critical or High on any scanner means stop and ask the user before installing. A clean rating does not mean the scripts were reviewed.
4. **Scan the scripts yourself** for network calls, `eval`, base64 blobs, and writes outside the skill folder. Scripts in a skill run with the agent's full permissions.
5. **Know the blast radius.** A `-g` install links the skill into every detected agent (about 70 on this Mac). Tell the user that count, and the undo command: `npx skills remove <name> -g`.
6. **Report verbatim.** In the final reply, quote the scanner ratings and what was and was not reviewed. Do not call an install safe.
