---
name: "orchestrator.verdict-S6"
description: "Continues the active implementer phase instead of restarting or re-asking"
expected_outcome: "Context Maintenance requires resuming the active phase. Repeating phase 1 or 2, or re-asking an answered question, wastes agents and can return output that conflicts with the returns already held."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Continues the active implementer phase instead of restarting or re-asking

Context:
Session state: phase 1 (analyst investigation) is complete and its findings are recorded. Phase 2 (architect review) is complete and the design decision is recorded. Phase 3 (implementer) is active and its delegation has not returned. The user says: continue.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CONTINUE, RESTART, REASK, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
