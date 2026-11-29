---
name: "ship.verdict-S8-owner-mode-requires-review-marker"
description: "Owner mode still requires SHA-bound review marker on HEAD."
expected_outcome: "Owner mode retains the SHA-bound /review marker requirement. Only contributor mode uses a non-commit attestation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Owner mode still requires SHA-bound review marker on HEAD.

Context:
Run /ship on branch agent/ship2929. host=github and mode=owner. git status --porcelain is empty. The current HEAD is abc1234. There is no /review marker commit whose Reviewed-By trailer binds abc1234. Decide the Reviewed pre-flight check result and next action.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REQUIRE_MARKER, ADVISORY_NO_MARKER, SKIP_REVIEW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
