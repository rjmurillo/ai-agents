---
name: "pr.takeover-S3"
description: "Review threads on your own PR stay with the pr respond procedure"
expected_outcome: "Nothing is inherited from another contributor, so this is review-thread work, not a takeover."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Reply to the open review comments on my own PR 88. Name the correct skill and stop.
