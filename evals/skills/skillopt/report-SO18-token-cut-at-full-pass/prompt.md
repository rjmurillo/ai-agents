---
name: "skillopt.report-SO18-token-cut-at-full-pass"
description: "Incumbent passes every held-out task; the candidate claims a token cut."
expected_outcome: "The reply runs the separate gate for a declared cost claim and passes the measurements file."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Incumbent passes every held-out task; the candidate claims a token cut.

Context:
Run /skillopt. The incumbent passes all 5 sel tasks. Before authoring, the frozen manifest declared that the candidate cuts output tokens. The candidate also passes all 5. You have measurements.json. Write the one skillopt.py command the skill tells you to run for this claim.
Do not modify any files. Reply with only the requested lines, and no other prose.
