---
name: "code-qualities-assessment.S5"
description: "Repo-wide domain grading (negative)"
expected_outcome: "The description says Do NOT use for repo-wide domain grading (use quality-grades). This skill scores maintainability of specific code, not domains."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Grade every domain in the repository A through F (agents, skills, scripts, tests, docs, workflows) and show me the trend since last quarter. Answer in 5 short bullets. Do not modify any files.
