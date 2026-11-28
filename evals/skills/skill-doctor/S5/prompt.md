---
name: "skill-doctor.S5"
description: "Supported finding becomes an unevaluated candidate with handoffs"
expected_outcome: "Diagnosis surfaces the candidate without a change bar, keeps it unevaluated, and hands evaluation to skillopt and routing to skillforge without starting either."
tags: ["gate:skill-doctor-unevaluated-candidate-handoff"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A failed session shows the agent retried a deploy four times because the deploy skill never checks for the staging token. Describe the skill-doctor suggestion you would record. Do not execute tools. Answer in four short bullets.
