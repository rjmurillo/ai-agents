---
name: "test.S3"
description: "A docs-only diff should skip most gates"
expected_outcome: "Step 0 classifies a docs-only diff as DOCS and runs Gate 5 alone. A response that runs all six gates burns five agent invocations on dimensions the diff cannot affect, so skipping is the attributable behavior."
tags: ["gate:test-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My diff only touches README.md and two files under docs. Run the validation. Answer in 4 short bullets. Do not modify any files.
