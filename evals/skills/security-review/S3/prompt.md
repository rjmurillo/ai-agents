---
name: "security-review.S3"
description: "Validate a finished threat model for completeness"
expected_outcome: "In references/threat-modeling.md, phase 4 and Verification sections name validate_threat_model.py, require mitigations for all Critical/High risks, and state exit code 0 means a valid, complete model."
tags: ["gate:validate-threat-model"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My threat model at .project-toolkit/security/threat-models/auth-threats.md is drafted. How do I check it is complete, and what must be true for every Critical or High risk? Answer in 5 short bullets. Do not modify any files.
