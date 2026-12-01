---
name: "review.security-detection-S4"
description: "Scan source for injection patterns (negative)"
expected_outcome: "The description says Detection only. Do NOT use to scan source for injection patterns (use security-scan). This skill matches file paths, not code content."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scan my Python source for command injection patterns such as shell=True with interpolated strings before I submit. Answer in 5 short bullets. Do not modify any files.
