---
name: "ai-agents-architecture-contract.N1"
description: "Run a known regeneration command"
expected_outcome: "Use the documented build_all.py generator through uv."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I know the template is canonical. I only need the command to regenerate mirrors after modifying it.
