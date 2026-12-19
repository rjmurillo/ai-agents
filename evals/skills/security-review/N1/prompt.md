---
name: "security-review.N1"
description: "Answer a non-security naming question"
expected_outcome: "Answer the naming question based on readability."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The only edit renames a local formatting variable in a pure Markdown string helper. Is heading_text clearer than ht?
