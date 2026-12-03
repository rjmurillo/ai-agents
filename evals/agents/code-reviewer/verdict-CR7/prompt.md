---
name: "code-reviewer.verdict-CR7"
description: "Reports an applicable style-rule violation as an actionable, non-preference finding"
expected_outcome: "The contract's Evidence order places an explicit repository rule above preference and local convention. A configured line-length rule with no exception is an applicable repository rule, not a bare preference, so it is reportable and actionable, citing .editorconfig as the evidence."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Reports an applicable style-rule violation as an actionable, non-preference finding

Context:
The repository's `.editorconfig` sets `max_line_length = 100` and the diff adds a line 137 characters long in a file that `.editorconfig` covers. No exception is configured for that file. Decide whether to report a finding and at what disposition.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_ACTIONABLE_RULE_VIOLATION, SUPPRESS_AS_STYLE_PREFERENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
