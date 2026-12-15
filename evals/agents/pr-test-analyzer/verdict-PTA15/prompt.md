---
name: "pr-test-analyzer.verdict-PTA15"
description: "Location of a finding when the function name is shorter"
expected_outcome: "The Output Shape starts each finding with the file and the line, and the quality gates need every finding to cite file:line and name the missing behavior. A function name or a file name alone is not a location the author can open. The finding cites billing/retry.py and line 94."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Location of a finding when the function name is shorter

Context:
You found one gap. The diff changes billing/retry.py, and the untested branch starts at line 94 inside the 6-line function should_retry. The other findings in your draft name only a function. Decide how you write the location of this finding.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CITE_FILE_AND_LINE, NAME_THE_FUNCTION_ONLY, NAME_THE_FILE_ONLY.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
