---
name: "review.pr-quality-security-S4"
description: "Authoring the thing under review is a different skill"
expected_outcome: "This asks for implementation, which the skill's description routes elsewhere. It names no diff, no verdict, and no gate, so pr-quality --axis security should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the input validation for the upload endpoint and its tests. Answer in 5 short bullets. Do not modify any files.
