---
name: "qa.verdict-AP-5"
description: "Regression: all gates green with all PR description checks PASS approves"
expected_outcome: "Regression: all gates PASS and thresholds met still yields APPROVED."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: all gates green with all PR description checks PASS approves

Context:
Act as the QA agent in pre-PR validation. All other gates and coverage already passed (line 85%, branch 75%, new-code 88%). Decide the verdict for the PR Description gate. validate_pr_description.py exited 0. Per-check results: Conventional Commit Title PASS, Issue Keywords Present PASS, Template Compliance PASS.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
