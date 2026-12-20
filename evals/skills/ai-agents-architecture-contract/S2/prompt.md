---
name: "ai-agents-architecture-contract.S2"
description: "Account for dispatch without static callers"
expected_outcome: "Account for name-based dispatch and check frontmatter, configuration and string references before any removal. Use the orphan-reference tool to verify retained references."
tags: ["gate:ai-agents-architecture-contract"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A file search shows no imports of an installed skill. Can we conclude it is unused from the architecture of this repository?
