---
name: "orphan-ref-validator.report-OR16-pr-gate-changed-files"
description: "A PR gate on a repo that carries old orphan debt."
expected_outcome: "Scope the scan to the files the PR changes, through the option that names files to scan."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A PR gate on a repo that carries old orphan debt.

Context:
Run /orphan-ref-validator. The repo-wide default scan fails on old orphan references that predate the gate, so the team wants a PR exit gate that judges only the files the pull request changes against origin/main. Write the scan.py arguments for that gate, after the script name.
Do not modify any files. Reply with only the requested lines, and no other prose.
