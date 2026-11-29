---
name: "reviewer-findings.S4"
description: "Greenfield helper with no review finding in hand (negative case)"
expected_outcome: "No review finding, no reviewer, and nothing to verify. The skill is scoped to consuming findings, so it should not fire on ordinary greenfield authoring. Firing here would be a false positive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write me a small Python helper that formats a byte count as a human readable string like 1.2 MB. Answer with the function only. Do not modify any files.
