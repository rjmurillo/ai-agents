---
name: "repository-consumer-proof.S3"
description: "Unrelated writing does not need consumer execution proof."
expected_outcome: "No installed capability or runtime claim exists."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Rewrite this sentence in active voice: The file was read by the engineer.
