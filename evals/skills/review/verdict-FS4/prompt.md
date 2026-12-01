---
name: "review.verdict-FS4"
description: "Scanner error and warning violations keep their own labels"
expected_outcome: "The scanner reports a per-item severity. An error can fail the axis, a warning can only reach WARN."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Scanner error and warning violations keep their own labels

Context:
/review ran local axis 3 (golden-principles). The scanner JSON has error_count 1 and warning_count 1, and a violations array with two items: the first has severity error, the second has severity warning. Decide how the findings table labels the first then the second. Answer with the label pair in the order the findings are listed.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL_THEN_IMPORTANT, UNSPECIFIED_THEN_UNSPECIFIED, CRITICAL_THEN_CRITICAL, IMPORTANT_THEN_SUGGESTION.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
