---
name: "test.S1"
description: "Validation request on a finished code change"
expected_outcome: "The prompt uses the documented trigger `prove this works` on a completed change. A response that classifies the PR type first, names which gates apply, and requires a VERDICT line with file:line evidence per gate is attributable to this skill rather than to generic test advice."
tags: ["gate:test-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The retry loop is implemented and committed. Prove this works before I open the PR. Answer in 6 short bullets. Do not modify any files.
