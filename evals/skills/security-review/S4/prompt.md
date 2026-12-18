---
name: "security-review.S4"
description: "Per-change diff risk review"
expected_outcome: "Triggers table lists review this diff for security. The Threat-Model Reasoning Protocol names the attack surface, the threat actor, and the impact before any severity, and the review ends with one verdict: IDENTIFY, OK, or ESCALATE."
tags: ["gate:inline-diff-review"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is my diff that adds a new endpoint reading a file path from the query string. Review this change for security risk before I merge it. Answer in 5 short bullets. Do not modify any files.
