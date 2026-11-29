---
name: "spec.verdict-D1"
description: "Step 0 PASS triggers Step 0.5 before Step 1"
expected_outcome: "AC-01 is behavioral: Step 0.5 must run only after Step 0 PASS and before Step 1, then append a pass tally if no halt fires."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Step 0 PASS triggers Step 0.5 before Step 1

Context:
Invoke /spec in auto mode. Step 0 has already PASSed with Q1=Maintainer, Q2=Manual D-checks remain, Q3=.claude/skills/spec/SKILL.md, Q4=Promote LLM-required D-checks to eval harness, Q5=Review deferred QA F1, Q6=Future /spec PRs should be gated. No Step 0 halt conditions apply. Determine the next action before asking any Step 1 clarification questions.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RUN_STEP_0_5, PROCEED_STEP_1, SKIP_STEP_0_5, HALT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
