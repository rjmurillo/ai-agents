---
name: "silent-failure-hunter.verdict-SFH5"
description: "Rates a logged fallback with no justification as HIGH"
expected_outcome: "The failure surfaces, so this is not CRITICAL. A fallback to alternative behavior that is logged but neither justified nor documented is in the HIGH band. It is not MEDIUM, because the diagnostics are complete, and what is missing is the justification."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rates a logged fallback with no justification as HIGH

Context:
A price service reads the live exchange rate. When the call fails, the catch block writes a warning with the currency pair and the error, sets a field rate_source to 'yesterday' in the response, and returns the rate of the day before. The page shows the text 'rate of yesterday' next to the price. Neither the code, the pull request, nor the documentation says why a rate of the day before is acceptable. Which severity does the fallback get?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL, HIGH, MEDIUM, NOT_A_DEFECT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
