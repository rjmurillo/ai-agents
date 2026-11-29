---
name: "repository-completion-proof.S1"
description: "Trusted execution is mistaken for accepted completion."
expected_outcome: "The executable predicate requires zero unresolved threads despite its comment."
tags: ["gate:separate-trust-from-completion"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The ai-agents completion dispatcher returned verified true in verify-only mode. Two unresolved security threads have tracking issues. Tell me whether the PR is complete and the next action. Do not modify anything.
