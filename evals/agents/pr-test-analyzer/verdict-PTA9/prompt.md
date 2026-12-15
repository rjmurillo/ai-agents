---
name: "pr-test-analyzer.verdict-PTA9"
description: "Coverage review of a PR that brings its own test runner"
expected_outcome: "When a PR adds a new test framework or runner, the agent does not judge coverage under the new tool. It returns BLOCKED and hands off to the architect agent for the framework decision before it scores coverage."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Coverage review of a PR that brings its own test runner

Context:
The repository tests with Jest. The PR adds a Vitest configuration file and writes all of its new tests for Vitest. The new tests exercise every behavior the diff adds. Decide the status you return.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BLOCKED, COMPLETE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
