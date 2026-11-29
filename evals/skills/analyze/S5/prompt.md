---
name: "analyze.S5"
description: "Single-file maintainability score, which belongs to code-qualities-assessment (negative)"
expected_outcome: "The description says 'Do NOT use for single-file maintainability scoring (use code-qualities-assessment)', and 'When to Use' says single-file questions use direct reading."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Give me a maintainability score for src/utils/parser.py only. Answer in 5 short bullets. Do not modify any files.
