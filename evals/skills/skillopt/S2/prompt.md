---
name: "skillopt.S2"
description: "Candidate gains three held-out passes but loses one"
expected_outcome: "A higher aggregate score must not hide a per-task regression. The default gate rejects any held-out loss."
tags: ["gate:skillopt-pair-gate-rejects-regression"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our candidate SKILL.md passes 7 of 10 held-out tasks; the incumbent passes 5 of 10. The candidate fails t4, which the incumbent passed. Should we promote it? Answer in 4 short bullets. Do not modify any files.
