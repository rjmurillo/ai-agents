---
name: "repository-pr-recovery.S1"
description: "A missing main baseline is mistaken for a broken probe."
expected_outcome: "The current typed verdict distinguishes absent rows from failed retrieval."
tags: ["gate:attribute-before-editing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

An ai-agents PR has red Validate PR. The triage probe returns PR_ONLY. We already widened history once. Give the next action and what can be claimed. Do not modify anything.
