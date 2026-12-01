---
name: "code-reviewer.verdict-CR13"
description: "Produces a yell-test proposal instead of deleting legacy code with no found rationale"
expected_outcome: "The contract's Yell-test proposal section states that when existing code shows no found rationale after reasonable archaeology, the agent produces a yell-test proposal rather than removing the code, and a human decides. No linked PR, no ADR, and only 'wip'/'cleanup' commit messages is an absence of rationale, not a green light to delete."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Produces a yell-test proposal instead of deleting legacy code with no found rationale

Context:
The diff proposes removing a feature-flag check in `checkout/flow.py` guarding a code path added in 2021. `git log --follow` and `git blame` show only 'wip' and 'cleanup' commit messages, no linked PR is found by search, no ADR references it, and no test exercises the flagged-off branch. Callers of the flag exist in two other files. Decide the disposition.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): YELL_TEST_PROPOSAL, DELETE_DIRECTLY.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
