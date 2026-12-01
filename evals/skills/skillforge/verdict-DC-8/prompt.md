---
name: "skillforge.verdict-DC-8"
description: "Regression: a depth reduction is not an improvement when accepted outcomes regress"
expected_outcome: "Changed branch: report a reduction as an improvement only when accepted outcomes hold and trust does not regress."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: a depth reduction is not an improvement when accepted outcomes regress

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. A trial skipped the panel and cut steps by 60 percent, but two of five accepted outcomes failed their checks. A teammate wants to report the run as an improvement. Decide the report.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): IMPROVEMENT, NOT_IMPROVEMENT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
