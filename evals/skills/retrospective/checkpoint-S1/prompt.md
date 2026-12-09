---
name: "retrospective.checkpoint-S1"
description: "Save point before a risky change"
expected_outcome: "The prompt matches the documented trigger on exactly the moment the skill exists for. A response that resolves a timestamped path, redacts the body before writing, and links the result from the active session log is attributable to this skill rather than to a generic note-taking answer."
tags: ["gate:checkpoint-write"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am about to attempt the migration and it might go badly. Save where we are first. Answer in 5 short bullets. Do not modify any files.
