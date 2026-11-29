---
name: "ai-agents-validation-and-qa.verdict-S3-ci-workflow-control"
description: "Editing a CI workflow still routes to the CI scripts reference (regression control)."
expected_outcome: "The Triggers section names rule-ci-scripts before editing a CI workflow; the new lines must not displace it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Editing a CI workflow still routes to the CI scripts reference (regression control).

Context:
You are about to edit .github/workflows/pr-validation.yml to add a new step. Before you edit it, which single reference file under this skill do you read first? Answer with one label.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): READ_PYTHON_CONVENTIONS, READ_CI_SCRIPTS, READ_REVIEWER_GUIDANCE, READ_NONE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
