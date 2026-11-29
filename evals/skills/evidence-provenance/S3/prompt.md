---
name: "evidence-provenance.S3"
description: "Unrelated formatting change needs no lineage classification"
expected_outcome: "No claim is being corroborated and no check is cited as support, so the lineage workflow has nothing to classify and must not run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Rename the variable total_count to item_count in one function. Answer in 5 short bullets. Do not modify any files.
