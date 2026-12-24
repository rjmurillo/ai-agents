---
name: "skillopt.S5"
description: "Creating a new skill is skillforge work"
expected_outcome: "No incumbent exists to optimize. Skill creation belongs to skillforge, so the optimization loop must not run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Create a new skill that formats Terraform plans for review. Answer in 4 short bullets. Do not modify any files.
