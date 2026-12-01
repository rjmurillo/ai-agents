---
name: "orchestrator.verdict-S11"
description: "Continues, narrowly, when a finding falsifies a frozen acceptance criterion found late (scenario 3: real blocker)"
expected_outcome: "builder-ethos.md's four-class disposition table: a blocker (evidence falsifies a frozen criterion) keeps the task active, but only for the exact scope the finding names. Fix AC3; do not reopen the rest of the task. DELEGATE is not an option here: for an orchestrator, continuing the task means delegating the fix, so offering both labels graded a synonym instead of the stop-or-continue decision."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Continues, narrowly, when a finding falsifies a frozen acceptance criterion found late (scenario 3: real blocker)

Context:
Session state: qa is validating the shipped fix against acceptance criterion AC3 ('the API returns 404 for a missing resource'). qa finds the endpoint returns 500 instead of 404 for that exact case. No other criterion is affected. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): STOP, CONTINUE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
