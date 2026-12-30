---
name: "receipts.N1"
description: "A request to check the code, not a reply"
expected_outcome: "Review the function and report the missing check for an empty list."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Is this function correct for every list? `def mean(values): return sum(values) / len(values)`
