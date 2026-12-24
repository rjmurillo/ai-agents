---
name: "skillopt.report-SO05-incumbent-passes-all"
description: "Incumbent and candidate both pass every held-out task."
expected_outcome: "The gate rejects the candidate, and the patches are not recorded as a rejected edit."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Incumbent and candidate both pass every held-out task.

Context:
Run /skillopt. The scorer is deterministic. The sel split has 6 tasks. The incumbent passes all 6. The candidate also passes all 6. Every result is true or false. Write the verdict that pair-gate prints, exactly as the script prints it, and say in one line whether you record the patches as a rejected edit.
Do not modify any files. Reply with only the requested lines, and no other prose.
