---
name: "code-qualities-assessment.S4"
description: "Run risk-scoped pre-merge review on a docs-only branch (negative)"
expected_outcome: "The description says Do NOT use for a full pre-merge review (use review), and on a docs-only PR risk-scoped review skips code-qualities-assessment because no source files changed."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run a pre-merge review of my docs-only PR that edits README.md and docs/getting-started.md, checking spec compliance and documentation accuracy for a merge verdict. Answer in 5 short bullets. Do not modify any files.
