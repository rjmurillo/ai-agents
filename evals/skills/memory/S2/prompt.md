---
name: "memory.S2"
description: "About to change an existing system"
expected_outcome: "Decision Tree routes 'About to change existing code, a constraint, or a protocol' to references/gate.md, marked BLOCKING: 'search the why first, then change'."
tags: ["gate:memory-router"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am about to change an existing validator and am unsure which memory step applies first. Which memory operation, and is it advisory or blocking? Answer in 5 short bullets. Do not modify any files.
