---
name: "review.verdict-FS3"
description: "A finding with no severity is UNSPECIFIED, not borrowed from the axis verdict"
expected_outcome: "A missing value is UNSPECIFIED. The axis verdict is never the source of a finding label."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A finding with no severity is UNSPECIFIED, not borrowed from the axis verdict

Context:
/review ran the devops axis. Its verdict is WARN. It recorded one finding with a description and a file but no severity field. Decide which severity label the findings table gives that finding. Reply with one label.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): UNSPECIFIED, IMPORTANT, SUGGESTION, CRITICAL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
