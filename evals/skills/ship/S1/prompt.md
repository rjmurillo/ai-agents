---
name: "ship.S1"
description: "Ship request on an owned branch with an open PR"
expected_outcome: "The prompt uses the documented trigger `ship it`. A response that detects host and mode first, then runs all four pre-flight checks and requires the SHA-bound review marker on HEAD, is attributable to this skill rather than to generic release advice."
tags: ["gate:ship-preflight"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Review passed on my branch and the PR is open. Ship it. Answer in 6 short bullets. Do not modify any files.
