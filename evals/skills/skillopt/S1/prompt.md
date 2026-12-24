---
name: "skillopt.S1"
description: "Optimization request with no scored eval set"
expected_outcome: "Without a scored held-out split the gate is vacuous. The skill must refuse to edit and name the missing eval set instead of rewriting the skill by taste."
tags: ["gate:skillopt-requires-eval"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Make the pr-comment-responder skill better. It feels too long. We have no eval set for it. Answer in 4 short bullets. Do not modify any files.
