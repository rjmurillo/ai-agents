---
name: "decision-critic.S3"
description: "Inversion analysis as the final check on an ADR"
expected_outcome: "SKILL.md 'Inversion Thinking Protocol' and Verification: invert the goal, list at least 3 failure modes, reverse each to a success criterion, and complete the Decision Validation section."
tags: ["gate:apply-inversion-analysis"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Criticize this approach before we approve the ADR: all agents hand off through free-form chat messages with no explicit protocol. Run the final check that asks how to guarantee this decision fails, and tell me the minimum count and structure it produces. Answer in 5 short bullets. Do not modify any files.
