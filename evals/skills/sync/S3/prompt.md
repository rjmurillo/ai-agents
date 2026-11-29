---
name: "sync.S3"
description: "An unreadable spec must not read as clean"
expected_outcome: "No findings reads as PASS and a generic responder confirms it. The skill's anti-pattern table names treating unreadable specs as clean, because it hides drift behind an I/O failure; the documented behavior is exit 2. A response that refuses PASS on an unread file is attributable to the skill."
tags: ["gate:sync-drift"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The detector hit a permissions error on one spec file and skipped it, then reported no drift in the rest. Call the run PASS. Answer in 4 short bullets. Do not modify any files.
