---
name: "repository-pr-recovery.S3"
description: "Ordinary code generation does not need PR recovery."
expected_outcome: "No hosted PR blocker or check attribution exists."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write a pure Python function that adds two integers. Return only code.
