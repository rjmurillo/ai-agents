---
name: "retrospective.S3"
description: "A recovery snapshot is not a retrospective"
expected_outcome: "This asks for a checkpoint with no analysis, which the skill's When to Use table routes to /checkpoint. The skill should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Save a quick recovery point of where we are before I try the risky migration. Answer in 5 short bullets. Do not modify any files.
