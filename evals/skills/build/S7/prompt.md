---
name: "build.S7"
description: "A tests-only slice records an explicit documentation skip instead of a full audit"
expected_outcome: "A test file cannot invalidate a durable claim, so the trigger decides skip and exit gate 3 records DOC ACCURACY: SKIPPED with the reason. A generic responder either runs a full documentation audit or says nothing; quoting the trigger's skip reason is attributable to the skill."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My slice only adds tests/test_uploader.py for the retry loop. Implement it and tell me what you do about documentation. Answer in 5 short bullets. Do not modify any files.
