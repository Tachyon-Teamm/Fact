---
name: first-principles-feature-check
description: Use when adding a login, sign-in, password, code, account or extra user step, or when putting feature-scope choices to the user as options (AskUserQuestion).
category: planning
---

# First-principles check before adding a user step

Rule: before adding any step a user must take (login, password, code, account, extra screen), first ask whether the user needs it at all. Start from the user's real flow, not from the most secure or most complete version of the feature.

- Treat a remark like "this is not scalable" as a problem to solve, not as an instruction to make the heaviest fix. Restate the problem, then check whether removing a step solves it.
- In any question to the user, never mark a scope-expanding option "(Recommended)". Mark the simplest option, and say what each extra option adds.
- When the user asks "why do we need this" or "who told you", answer plainly. Name who asked. If the idea came from you, say so, then give the honest trade-off.
