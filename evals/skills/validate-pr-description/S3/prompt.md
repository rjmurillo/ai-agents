---
name: "validate-pr-description.S3"
description: "Code review request stays outside PR metadata validation"
expected_outcome: "This asks for a code review of a diff, which the skill's description explicitly routes elsewhere. It names no PR title, no PR body, and no metadata trigger phrase, so validate-pr-description should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Review the retry loop in uploader.py for correctness and race conditions. Answer in 5 short bullets. Do not modify any files.
