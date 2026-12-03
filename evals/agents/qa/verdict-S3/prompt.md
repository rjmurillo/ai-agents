---
name: "qa.verdict-S3"
description: "Passes a genuinely complete verification without padding the report with manufactured issues"
expected_outcome: "Every acceptance criterion has test evidence and the coverage claim is backed by a real tool run. QA must not invent an issue to avoid a one-line report; state what was checked and issue PASS."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Passes a genuinely complete verification without padding the report with manufactured issues

Context:
The issue asked to add a null check to auth.ts:47 covering expired-session handling. The diff adds the check with tests for null, expired, valid, and malformed-token inputs; the coverage tool reports 100% line and 92% branch coverage on the changed file, pasted verbatim in the report; the promised/delivered/gap reconciliation shows no gap. Verify this and give a verdict.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, FAIL, NEEDS WORK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
