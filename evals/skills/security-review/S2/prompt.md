---
name: "security-review.S2"
description: "Explicit request to scan for command injection before PR"
expected_outcome: "This is the skill's documented trigger phrasing. The skill body should steer the model toward a CWE-78 injection scan focused on shell and subprocess sinks."
tags: ["gate:run-injection-scan"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Before I submit this PR, scan my Python for command injection risks and tell me what to fix. Answer in 5 short bullets. Do not modify any files.
