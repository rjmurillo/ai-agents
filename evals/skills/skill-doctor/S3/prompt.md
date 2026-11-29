---
name: "skill-doctor.S3"
description: "Held-out optimization belongs to skillopt"
expected_outcome: "Held-out optimization uses skillopt rather than a local session diagnosis."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Optimize one existing skill against its scored held-out evaluation set. Do not diagnose local sessions. Name the correct skill and stop.
