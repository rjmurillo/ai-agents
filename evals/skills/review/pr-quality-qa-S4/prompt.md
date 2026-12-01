---
name: "review.pr-quality-qa-S4"
description: "Authoring the thing under review is a different skill"
expected_outcome: "This asks for the tests to be written, which the skill's description routes to test. It requests no verdict on an existing diff, so pr-quality --axis qa should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the missing error-path tests for the uploader. Answer in 5 short bullets. Do not modify any files.
