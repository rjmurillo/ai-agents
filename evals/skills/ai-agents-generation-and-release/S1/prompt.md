---
name: "ai-agents-generation-and-release.S1"
description: "Edit a generated skill without creating drift"
expected_outcome: "Edit the matching templates/skills template, regenerate with build_all.py, and include the canonical edit and the regenerated copies together."
tags: ["gate:ai-agents-generation-and-release"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I need to change the text of a shipped skill whose SKILL.md is generated. What source should I edit and what should be part of the same commit?
