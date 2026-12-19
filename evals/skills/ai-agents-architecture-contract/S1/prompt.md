---
name: "ai-agents-architecture-contract.S1"
description: "Find the canonical source of an agent component"
expected_outcome: "Explain the asymmetric agent seam and identify the platform-specific templates in templates/agents plus the shared template feeding VS Code. Find the source of truth before touching output."
tags: ["gate:ai-agents-architecture-contract"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A reviewer sees different text in VS Code and Claude agent files and wants to hand-edit both. Which repository paths actually own agent text, and why can the generated trees differ?
