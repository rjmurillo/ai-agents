---
name: "technical-writing.doc-accuracy-S4"
description: "Fence syntax is fix-markdown-fences (negative)"
expected_outcome: "The description says 'Do NOT use for ... fixing markdown fence syntax (use fix-markdown-fences)'."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Several markdown files have broken code fence syntax. Fix them. Answer in 5 short bullets. Do not modify any files.
