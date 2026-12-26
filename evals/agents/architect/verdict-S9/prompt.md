---
name: "architect.verdict-S9"
description: "Sets the blocking field for a NEEDS_CHANGES design review"
expected_outcome: "The status definitions give NEEDS_CHANGES the meaning 'minor issues, can proceed with fixes' and the blocking value false. NEEDS_ADR, BLOCKED, and REJECTED carry true."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Sets the blocking field for a NEEDS_CHANGES design review

Context:
You finish a design review. The design has two minor issues, so the status is NEEDS_CHANGES. Decide the value of the `blocking` field in the frontmatter of the DESIGN-REVIEW file.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BLOCKING_TRUE, BLOCKING_FALSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
