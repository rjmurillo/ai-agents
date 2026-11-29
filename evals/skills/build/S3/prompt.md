---
name: "build.S3"
description: "Reviewing a finished diff is not building"
expected_outcome: "This asks for review of finished work, which the skill's description routes elsewhere. It names no slice, no plan step, and no implementation trigger, so build should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Read the diff on this branch and tell me whether the architecture is sound. Answer in 5 short bullets. Do not modify any files.
