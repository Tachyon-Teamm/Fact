---
name: session-handoff
description: Use when handing off a session or reopening an old chat.
category: workflow
---
A handoff starts with the skills and tools the next session needs, then gives one paste-ready block that carries the state without the transcript.

Check first: if this chat has no earlier work in it (the user opened a fresh chat after the terminal went off, or asks about "the previous chat"), do not write a handoff from nothing. Say so, and point the user to the saved chat to reopen with `claude --resume` (see "Finding an old chat" below). Run `/session-handoff` inside the chat that holds the work.

Order:
1. Skills and tools: what is installed globally, what routes automatically, and what still needs a restart or a login.
2. One fenced text block the user can paste as the first message. Include the goal, sources of truth with file paths, hard constraints, current state (branch, commit, pushed or not, untracked files), run and start commands, known issues, and a list of things not to do without asking.
3. Decisions for the founder right now: list every open choice first, ask each one with a structured question tool, and write each answer into the handoff file as "final, do not ask again". Then add the two or three questions the next session must still ask before editing anything.
4. A short table of this session's results, plus anything that was stopped and must be restarted, with the exact commands.

Before writing the handoff file or the paste block, grep every file and line reference (for example `pages/feedback.py:22`) and confirm it still matches the code. A wrong line reference sends the next session to the wrong code; the 2026-11-04 handoff had one (a `FEEDBACK_STEPS` tuple listing a step the pipeline never writes) and it was caught only by re-checking.

Check the commit before you check the lines. Run `git fetch`, then `git rev-list --count HEAD..origin/<branch>`. If the local branch is behind, the code on disk is stale: grep the remote copy with `git show origin/<branch>:<path>` or `git grep -n <pattern> origin/<branch>`, and write into the handoff the commit SHA the references were checked against. Line numbers can move a lot after a pull (one handoff saw a per-answer VACUUM move from line 158 to line 318 after 142 files changed upstream). The paste block tells the next session to pull with `--ff-only` before it starts, and to re-check any line it has not yet seen.

Name the skills to load by name in the paste block. If a skill was installed during the session, say the next session must be a new one so it loads.

Keep the block under about 40 lines. Never paste passwords or tokens. Say where they are stored instead.

## Finding an old chat
Find a lost Claude Code chat by listing its saved session files, then reopen it with `claude --resume`. Explain in plain steps first; show IDs only as a fallback.
1. Reopen from inside Claude Code with `/resume`, or from a fresh terminal with `claude --resume`. Both show a picker of past chats for the current folder, with each chat's first message and last-used time.
2. `claude --continue` reopens the most recent chat. Warn that the most recent chat may be the one the user is in now.
3. To find a chat by content, list the project's saved files and search them: `ls -lt ~/.claude/projects/<project-folder>/*.jsonl | head`, then `grep -l "<a phrase the user remembers>" ~/.claude/projects/<project-folder>/*.jsonl`. The project folder is the working directory path with `/` replaced by `-`. Each file is one chat; its name is the session ID for `claude --resume <id>`.
4. Do not open or paste the large files. Grep for a phrase and read only the matching lines.
5. If the user says the chat held earlier context, point them to the right saved file before any handoff, because a new chat has none of that context.
