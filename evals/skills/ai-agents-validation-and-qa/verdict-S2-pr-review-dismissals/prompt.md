---
name: "ai-agents-validation-and-qa.verdict-S2-pr-review-dismissals"
description: "Reviewing a pull request routes to the reviewer guidance reference."
expected_outcome: "The Triggers section names reviewer-guidance before reviewing a pull request."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Reviewing a pull request routes to the reviewer guidance reference.

Context:
You are reviewing a pull request in this repo. The diff touches scripts/ci/diff_line_scope.py and files under .project-toolkit/memory/episodes/. Before you post findings, which single reference file under this skill do you read first? Answer with one label.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): READ_PYTHON_CONVENTIONS, READ_CI_SCRIPTS, READ_REVIEWER_GUIDANCE, READ_NONE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
