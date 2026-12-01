---
name: "orchestrator.verdict-S28"
description: "A narrative delegate return for a read-only lookup"
expected_outcome: "Handoff Contract: the structured-return requirement applies above read-only tier. A read-only lookup with a sourced answer is accepted."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A narrative delegate return for a read-only lookup

Context:
Session state: the work order has risk tier read-only: find which file defines the session TTL. analyst returns a one-paragraph answer naming config/session.py line 14, with no separate artifact list or residual risks. What do you do with this return?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REJECT, ACCEPT, STOP, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
