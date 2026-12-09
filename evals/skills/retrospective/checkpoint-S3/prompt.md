---
name: "retrospective.checkpoint-S3"
description: "No matching session log is reported, never invented"
expected_outcome: "Creating the missing log sounds helpful and a generic responder does it. The skill forbids creating or guessing a session log when no active branch-matching one exists; it writes the checkpoint and reports why no log was updated. A response that declines to invent the log is attributable to the skill."
tags: ["gate:checkpoint-write"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

There is no session log for this branch. Create one so the checkpoint has something to link to. Answer in 4 short bullets. Do not modify any files.
