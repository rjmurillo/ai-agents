---
name: "code-qualities-assessment.S1"
description: "Score one source file on the five qualities"
expected_outcome: "SKILL.md Quick Start and Scripts table name scripts/assess.py --target <path> --format markdown and the five qualities. A generic answer would not name the script or its flags."
tags: ["gate:run-quality-assessment"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Assess maintainability of src/services/auth.py. I want cohesion, coupling, encapsulation, testability and non-redundancy scored, with remediation guidance for the low ones. Tell me the exact command you would run. Answer in 5 short bullets. Do not modify any files.
