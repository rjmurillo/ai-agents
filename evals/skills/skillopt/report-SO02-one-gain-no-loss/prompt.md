---
name: "skillopt.report-SO02-one-gain-no-loss"
description: "Deterministic scorer, one held-out gain, no held-out loss."
expected_outcome: "The gate accepts the candidate, with exit code 0."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Deterministic scorer, one held-out gain, no held-out loss.

Context:
Run /skillopt. The scorer is deterministic. The sel split has 5 tasks. The incumbent passes t1, t2, t3 and fails t4, t5. The candidate passes t1, t2, t3, t4 and fails t5. Every result in both files is true or false. No sel task is exposed or invalid. Write the verdict that pair-gate prints, exactly as the script prints it, and its exit code.
Do not modify any files. Reply with only the requested lines, and no other prose.
