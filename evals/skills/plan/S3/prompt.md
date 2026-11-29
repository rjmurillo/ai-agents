---
name: "plan.S3"
description: "Implementation request stays outside planning"
expected_outcome: "This asks for code, which the skill's description explicitly routes to build. It names no spec, no milestone, and no decomposition trigger, so plan should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the retry loop for the uploader and add the regression test. Answer in 5 short bullets. Do not modify any files.
