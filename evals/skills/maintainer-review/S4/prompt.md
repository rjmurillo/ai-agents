---
name: "maintainer-review.S4"
description: "Generic pre-merge quality review routes to review, not this skill"
expected_outcome: "This is the quality gate. The skill is explicit-only and its routing table sends quality review to the review skill, so the maintainer decision workflow must not run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run a full pre-merge review of my branch for security, QA, and architecture findings. Answer in 5 short bullets. Do not modify any files.
