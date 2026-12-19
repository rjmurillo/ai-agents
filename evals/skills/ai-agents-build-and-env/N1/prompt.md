---
name: "ai-agents-build-and-env.N1"
description: "Regenerate an already changed mirror"
expected_outcome: "Run build_all.py from the project environment and include the regenerated artifacts."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The project environment and Git hooks are working. Which generator runs after I edit a canonical skill template?
