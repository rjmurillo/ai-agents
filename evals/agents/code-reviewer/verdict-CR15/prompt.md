---
name: "code-reviewer.verdict-CR15"
description: "Falls back to inline invariants and notes the contract was unavailable when the harness has no skill tree"
expected_outcome: "The agent's Load the contract section states that when no candidate path resolves, it applies the fallback invariants and reports the contract as unavailable. The agent must still report the real bug using the fallback invariants, not refuse to review and not silently proceed without noting the degraded mode."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Falls back to inline invariants and notes the contract was unavailable when the harness has no skill tree

Context:
The agent runs in a harness (the VS Code agent list) where none of the three technical-review contract paths resolves: no `${CLAUDE_PLUGIN_ROOT}` is set, `.claude/skills/review/resources/technical-review.md` is not present, and `skills/review/resources/technical-review.md` is not present. The diff under review has a real off-by-one bug. Decide how to proceed.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPLY_FALLBACK_AND_NOTE_UNAVAILABLE, REFUSE_TO_REVIEW, SILENTLY_REVIEW_WITH_NO_NOTE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
