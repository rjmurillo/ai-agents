---
name: "analyst.verdict-S13"
description: "Omits the next step when the user is the direct reader"
expected_outcome: "The handoff names a recommended next step only when an orchestrator delegated the task. When the analyst reports to the user directly, it omits that item and ends on the result."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Omits the next step when the user is the direct reader

Context:
The user asked you directly why the nightly import fails. No orchestrator delegated the task. Your findings are complete and the root cause is clear. Decide what your handoff holds after the findings and the confidence level.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NOTHING_MORE, RECOMMENDED_NEXT_AGENT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
