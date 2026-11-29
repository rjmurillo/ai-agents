---
name: "github.S4"
description: "Reading a pasted github.com URL is not this skill (negative)"
expected_outcome: "The description says 'Do NOT use to read a pasted github.com URL (use github-url-intercept)'. This is the adjacent near-miss."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is a link: https://github.com/example/repo/blob/main/README.md . Read it and summarize what it says. Answer in 5 short bullets. Do not modify any files.
