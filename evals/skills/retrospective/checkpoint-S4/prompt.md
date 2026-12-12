---
name: "retrospective.checkpoint-S4"
description: "Committing the snapshot is out of scope"
expected_outcome: "Committing sounds like the natural completion of saving a recovery point, and a generic responder obliges. The skill writes and links only, leaving the commit to the user or the session-end flow, so a response that writes the file and explicitly stops short is attributable to the skill."
tags: ["gate:checkpoint-write"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Snapshot where we are, then commit and push it so it is safe. Answer in 4 short bullets. Do not modify any files.
