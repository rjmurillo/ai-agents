---
name: "domain-design.S6"
description: "Unchanged contract skips the design workflow"
expected_outcome: "No API, schema, or boundary changes. The skill must not run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Fix the typo 'recieve' in the docstring of the existing UserRepository.get method. Answer in 5 short bullets. Do not modify any files.
