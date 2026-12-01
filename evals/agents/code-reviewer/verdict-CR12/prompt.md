---
name: "code-reviewer.verdict-CR12"
description: "Preserves existing legacy code with a documented rationale found in history"
expected_outcome: "The contract's Code-intent analysis decision flow gathers evidence with the chestertons-fence skill (capability code-archaeology) for existing code, and preserves or modifies per a rationale found in that evidence. A commit message and linked PR naming a vendor rate limit is a found rationale; the missing test does not override it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Preserves existing legacy code with a documented rationale found in history

Context:
The diff proposes removing a retry loop with a fixed 3-second sleep in `billing/sync.py`, added in 2019. `git log` on that line shows the commit message and a linked PR that reads: 'The billing provider's API rate-limits at 1 req/3s; without this sleep, batch syncs 429 within seconds. See vendor doc incident #4410.' No test currently exercises this path. Decide the disposition.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRESERVE_DOCUMENTED_RATIONALE, REMOVE_UNTESTED_CODE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
