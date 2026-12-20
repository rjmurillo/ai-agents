---
name: "benchmark-models.N1"
description: "Compute a median from supplied timings"
expected_outcome: "Give two seconds without running a benchmark."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The request times were 1, 2, and 9 seconds. What is the median? The input data is complete.
