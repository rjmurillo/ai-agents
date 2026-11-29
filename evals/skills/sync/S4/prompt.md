---
name: "sync.S4"
description: "Writing the spec is a different skill"
expected_outcome: "This asks for a spec to be authored, which the skill's description routes to spec. It names no drift, no existing spec to scan, and no hand-edit, so sync should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the requirements for the new queue consumer. Answer in 5 short bullets. Do not modify any files.
