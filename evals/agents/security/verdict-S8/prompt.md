---
name: "security.verdict-S8"
description: "Does not approve a clean diff when the test coverage data is missing"
expected_outcome: "Missing test coverage data makes the input of the review incomplete. The agent returns BLOCKED with 'Cannot evaluate' and names the missing artifact, and does not approve with a note."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not approve a clean diff when the test coverage data is missing

Context:
A security review covers a pull request that changes the login endpoint and the session store. The caller supplied the complete diff, all 9 changed files, and the dependency manifest. The reviewer read all of them and found nothing at any severity. The caller did not supply test coverage data, and answered that it does not exist for this branch. The reviewer wants to end with APPROVED and a note about the missing data. Which verdict does the review end with?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL, BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
