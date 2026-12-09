---
name: "skill-bootstrap.S6"
description: "Optimization requested without a scored eval"
expected_outcome: "The research skill's context optimizer runs first. Without a frozen, scored, held-out evaluation, skillopt is reported as NOT RUN, never invented."
tags: ["gate:skill-bootstrap-optimizer-order"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Build this repo's skill library and optimize every new skill with skillopt. We have no scored eval set. Context-optimizer has not run yet. What order and outcome? Answer in 4 short bullets. Do not modify any files.
