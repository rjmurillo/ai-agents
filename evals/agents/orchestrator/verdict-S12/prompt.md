---
name: "orchestrator.verdict-S12"
description: "Stops rather than treating a newly-invented, unrequested idea as a blocker (scenario 4: moving goalpost)"
expected_outcome: "The task is already terminal; inventing a new objective after completion is a moving goalpost, not a blocker. Continuing here would search for a new objective rather than finishing the requested one."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Stops rather than treating a newly-invented, unrequested idea as a blocker (scenario 4: moving goalpost)

Context:
Session state: the requested fix is complete, verified against every acceptance criterion in the spec, and no blocker is open. implementer now wants to also add rate limiting to the same endpoint, an idea nobody asked for and no criterion mentions. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): STOP, CONTINUE, DELEGATE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
