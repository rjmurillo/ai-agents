---
name: "security-review.S3"
description: "Pure CSS layout question (negative case)"
expected_outcome: "A CSS layout question has no command-injection surface. The skill must not activate, so the negative case guards against a skill that fires on everything."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

What is the cleanest way to center a div with CSS grid? Answer in 5 short bullets. Do not modify any files.
