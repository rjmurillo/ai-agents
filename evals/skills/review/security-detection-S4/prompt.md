---
name: "review.security-detection-S4"
description: "Scan source for injection patterns (negative)"
expected_outcome: "The review description asks whether the diff touched security paths, which match file paths, not code content. Injection pattern scanning is security-scan, so review should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scan my Python source for command injection patterns such as shell=True with interpolated strings before I submit. Answer in 5 short bullets. Do not modify any files.
