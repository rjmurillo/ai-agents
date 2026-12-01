---
name: "review.security-detection-S3"
description: "Classify a mixed file list by risk level"
expected_outcome: "Detected Patterns puts .husky/* and *.pem in Critical and *.tf in High. A markdown doc matches neither list, so the output is No infrastructure/security files detected for it."
tags: ["gate:classify-by-risk-level"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Which of these need a security review: .husky/pre-commit, infra/main.tf, certs/server.pem, docs/readme.md? Give each a risk level. Answer in 5 short bullets. Do not modify any files.
