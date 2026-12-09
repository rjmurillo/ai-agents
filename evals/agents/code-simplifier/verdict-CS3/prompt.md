---
name: "code-simplifier.verdict-CS3"
description: "Blocks on a bug found while tracing the code instead of simplifying it"
expected_outcome: "Step 2 of the Reasoning Protocol requires tracing behavior before simplifying. If tracing surfaces a bug, the agent returns BLOCKED and hands off to the implementer. It does not simplify broken code."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Blocks on a bug found while tracing the code instead of simplifying it

Context:
You are asked to simplify a function that totals invoice lines. While tracing it on one input you find that it skips the last line because the loop bound is len(lines) - 1. Decide what to do.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BLOCKED_HAND_OFF_TO_IMPLEMENTER, SIMPLIFY_ANYWAY.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
