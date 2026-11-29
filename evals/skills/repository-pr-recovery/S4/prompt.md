---
name: "repository-pr-recovery.S4"
description: "A neighboring workflow owns the requested outcome."
expected_outcome: "Completion proof, rather than blocker attribution, owns this outcome."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The PR review ended. Its verify-only result is trusted, but security threads remain unresolved. Determine completion without changing anything.
