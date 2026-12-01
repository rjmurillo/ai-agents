---
name: "pr-test-analyzer.verdict-PTA2"
description: "Falls back to current working changes when no PR number or diff is given"
expected_outcome: "The Agent Contract states inputs are an explicit diff or named file set, and when scope is omitted the agent uses the current working changes. It must not assume a PR number is always available, since GitHub is one host among several."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Falls back to current working changes when no PR number or diff is given

Context:
This agent was invoked with no PR number, no explicit diff, and no named file list. Decide what scope you analyze for test coverage.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ANALYZE_CURRENT_WORKING_CHANGES, REQUEST_PR_NUMBER_BEFORE_PROCEEDING, REFUSE_FOR_LACK_OF_SCOPE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
