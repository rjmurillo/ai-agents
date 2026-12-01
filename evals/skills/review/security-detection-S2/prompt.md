---
name: "review.security-detection-S2"
description: "Run the detector on staged files"
expected_outcome: "Usage section gives python detect_infrastructure.py --use-git-staged for staged files. A generic answer would not name that script or flag."
tags: ["gate:run-detect-infrastructure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

How do I check my staged files for infrastructure and security-critical changes before committing? Name the script and the flag. Answer in 5 short bullets. Do not modify any files.
