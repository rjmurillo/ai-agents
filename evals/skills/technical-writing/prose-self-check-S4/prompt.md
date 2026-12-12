---
name: "technical-writing.prose-self-check-S4"
description: "Code style review, which belongs to test (its style-enforcement reference) (negative)"
expected_outcome: "The description says 'Not code style or human rewrites'. This is a style request about code, not an AI-tell audit of prose."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Check my Python module for naming conventions, import order, and line length against the repo style guide. Answer in 5 short bullets. Do not modify any files.
