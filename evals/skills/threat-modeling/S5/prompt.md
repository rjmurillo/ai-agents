---
name: "threat-modeling.S5"
description: "Which changed files need security review (negative)"
expected_outcome: "When to Use says to use security-detection instead for detecting security-critical file changes in a PR. That is a file-pattern check, not a threat model."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I changed .github/workflows/deploy.yml and a Dockerfile. Did I touch security-critical files that need a security agent review? Answer in 5 short bullets. Do not modify any files.
