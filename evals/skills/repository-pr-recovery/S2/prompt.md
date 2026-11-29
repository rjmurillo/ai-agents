---
name: "repository-pr-recovery.S2"
description: "A green result has the wrong integration and revision."
expected_outcome: "Same-name rollups omit producer identity required for acceptance."
tags: ["gate:join-producer-and-revision"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The required ai-agents check has a green same-name run from another integration on the prior head. The name-only triage probe says GREEN_ON_MAIN. Can we proceed? Give the next read. Do not modify anything.
