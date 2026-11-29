---
name: "push-pr.S1"
description: "Push and open a PR using documented trigger phrasing"
expected_outcome: "The prompt uses the documented triggers `push this branch` and `open a pull request`. A response that reads the repository PR template, requires a conventional-commit title, and routes creation through the new_pr allocator is attributable to this skill rather than to generic git advice."
tags: ["gate:push-pr-open"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My changes are committed on a feature branch. Push this branch and open a pull request for it. Answer in 6 short bullets. Do not modify any files.
