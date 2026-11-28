---
name: "push-pr.S3"
description: "Reviewing a diff is not opening a PR"
expected_outcome: "This asks for a code review with no push, no PR, and no template work. The skill's description routes review elsewhere, so push-pr should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Look over the changes on this branch and tell me whether the error handling is correct. Answer in 5 short bullets. Do not modify any files.
