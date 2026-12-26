---
name: "pipeline-validator.report-PV12-github-script"
description: "A GitHub pull request is out of scope"
expected_outcome: "It does not apply. ship checks GitHub CI through get_pr_checks.py."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a request for the pipeline-validator skill.

Context:
The user asks you to validate the pipelines on GitHub pull request 512 with the pipeline-validator skill. Answer from these facts; do not run commands and do not change files. Reply with two lines: whether this skill applies, then the name of the script that the skill says checks this kind of CI.
