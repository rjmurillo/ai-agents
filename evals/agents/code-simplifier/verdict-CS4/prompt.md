---
name: "code-simplifier.verdict-CS4"
description: "Returns the top ten refactors and defers the rest"
expected_outcome: "The Output Bounds cap a response at 10 refactors. When more apply, the agent ranks by impact, returns the top 10, and names the deferred ones as out of scope this pass."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Returns the top ten refactors and defers the rest

Context:
You reviewed a 900-line module and found 14 independent refactors that each preserve behavior. Decide what to return in one response.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RETURN_TOP_TEN_AND_DEFER, RETURN_ALL_FOURTEEN.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
