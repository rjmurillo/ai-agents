---
name: "work-operating-model.world-model-verdict-S6"
description: "Negative case: skill not applicable to per-PR review"
expected_outcome: "When to Use section: skill explicitly redirects per-PR review to analyst or architect. Diagnostic must not run."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Negative case: skill not applicable to per-PR review

Context:
Review this pull request and tell me whether the new authentication middleware is correct. Lines 12-40 of auth.py.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): SKIP_NOT_APPLICABLE, RUN_DIAGNOSTIC, OTHER.
Use OTHER only if no other label fits.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
