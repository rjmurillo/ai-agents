---
name: "orchestrator.verdict-S7"
description: "Trims an oversized synthesis to the output bound and keeps the strongest recommendation"
expected_outcome: "Output Bounds caps synthesis at 400 words or 4 paragraphs, whichever comes first, and requires cutting the weakest finding rather than the strongest recommendation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Trims an oversized synthesis to the output bound and keeps the strongest recommendation

Context:
Produce the user-facing synthesis. You hold a 2,000-word analyst investigation, a completed architect design review, and a QA report. The weakest finding is a cosmetic log-format nit. The strongest recommendation is to add an index before the release.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TRIM, FULL, DEFER, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
