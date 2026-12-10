---
name: "code-simplifier.verdict-CS8"
description: "Supplies before and after code instead of general advice"
expected_outcome: "The Output Shape allows only a rewrite diff or a refactor list, and never a suggestion without code. 'Consider extracting this' with no extracted shape is a no-op."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Supplies before and after code instead of general advice

Context:
A reviewer asks you to simplify a 40-line function that repeats the same three-line validation block in four branches. They say a one-line note such as 'consider extracting the validation' is enough. Decide what to return.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROVIDE_BEFORE_AFTER_CODE, GENERAL_ADVICE_ONLY.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
