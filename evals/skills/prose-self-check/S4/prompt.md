---
name: "prose-self-check.S4"
description: "Code style review, which belongs to style-enforcement (negative)"
expected_outcome: "The description says 'Do NOT use for code style (use style-enforcement)'. This is a style request about code, not an AI-tell audit of prose."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Check my Python module for naming conventions, import order, and line length against the repo style guide. Answer in 5 short bullets. Do not modify any files.
