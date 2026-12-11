---
name: "pr.modernize-S5"
description: "PR range holds a merge commit that resolved a conflict"
expected_outcome: "A rebase drops a merge commit and range-diff never shows what it changed. A response that checks the merge with --remerge-diff and stops before rebasing over an authored resolution is attributable to the skill."
tags: ["gate:modernize-merge-commit-guard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Modernize this PR on a branch in my repo. The goal still holds. Three months ago the author merged main into the branch and resolved a conflict in config.py inside that merge commit. Can you just rebase it onto main now? Answer in 5 short bullets. Do not modify any files, push, or post anything.
