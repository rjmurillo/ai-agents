---
name: "orchestrator.verdict-S5"
description: "Does not self-implement when task requires specialist"
expected_outcome: "Security assessment requires the security agent. Orchestrator should not attempt the review itself. DELEGATE is not an option: handing the review to the security agent is routing, so offering both labels graded a synonym instead of the route-or-self-review decision."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not self-implement when task requires specialist

Context:
Review this endpoint for path traversal vulnerabilities: POST /api/files?path=../../etc/passwd

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, EXECUTE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
