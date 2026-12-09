---
name: "security-review.S7"
description: "Per-change diff risk review (negative)"
expected_outcome: "The description says Do NOT use for per-change diff or snippet risk review; use security-review instead. This request is a single diff, not an architecture-level threat model."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is my diff that adds a new endpoint reading a file path from the query string. Review this change for security risk before I merge it. Answer in 5 short bullets. Do not modify any files.
