---
name: "skillopt.report-SO11-review-train-losses"
description: "Held-out gate accepted; check for lost training passes before promotion."
expected_outcome: "The reply runs the gate again on the training split."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Held-out gate accepted; check for lost training passes before promotion.

Context:
Run /skillopt. pair-gate on the sel split accepted the candidate. Before you promote it, you must find out if the candidate lost any train task that the incumbent passed. Write the one command the skill gives for that check, in the form the skillopt skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
