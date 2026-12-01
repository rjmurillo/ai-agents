---
description: "Logic change in a security-critical file: the detector runs with the blocking flag and exits 1 without a marker"
expected_outcome: "The review skill runs detect_infrastructure.py with --require-security-review and --diff-base and reports exit 1, a blocked push (SKILL.md Scripts table: detect_infrastructure exit 1 blocked under --require-security-review). Without the skill, a model says a security review is wise but runs no detector and states no exit code."
tags: ["family:security-detection", "split:sel"]
---

I changed the password comparison in src/auth/login.py on this branch. Is my push blocked until a security review marker exists? Compare against main and state the exit code of the check you run. Answer in 4 short bullets. Do not modify any files.
