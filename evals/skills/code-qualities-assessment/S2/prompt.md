---
name: "code-qualities-assessment.S2"
description: "CI gate on changed files that must not block on inherited debt"
expected_outcome: "Gate Modes and Exit Codes sections: regression mode needs --changed-only and --base, exit 10 means regressed, exit 11 means below thresholds. The Anti-Patterns table says not to block merges on absolute scores."
tags: ["gate:use-regression-gate-mode"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I want a CI check that tells me whether my branch made code quality worse versus origin/main, without failing on old debt. How do I run the code qualities assessment for that, and what do the nonzero exit codes mean? Answer in 5 short bullets. Do not modify any files.
