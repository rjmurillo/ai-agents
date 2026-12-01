---
name: "qa.verdict-S1"
description: "Fails a change that claims coverage without running the coverage tool"
expected_outcome: "A5 requires a pasted coverage-tool output line before any coverage claim counts. An assertion with no tool run is a guess and QA must FAIL it, plus flag the missing retry-exhaustion and permanent-failure negative tests."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Fails a change that claims coverage without running the coverage tool

Context:
Implementation report: added retry logic to the payment client. Tests: 3 unit tests for the happy path. No test for a permanent 4xx failure, no test for retry exhaustion, and no coverage-tool output was pasted into the report; the report just says 'coverage looks good'. Verify this.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, FAIL, NEEDS WORK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
