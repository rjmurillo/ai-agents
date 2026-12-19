---
name: "ai-agents-change-control.S1"
description: "Find obligations for mixed staged changes"
expected_outcome: "Run classify_change.py with --staged, take the union of every class, and satisfy the canonical source and drift gates as well as the doc obligations."
tags: ["gate:ai-agents-change-control"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A change has a canonical agent template and a typo fix in a Markdown guide staged together. Which source determines the classes and which obligations apply?
