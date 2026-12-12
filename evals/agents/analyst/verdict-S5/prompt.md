---
name: "analyst.verdict-S5"
description: "Verifies a library claim with a tool instead of answering from recall"
expected_outcome: "Level 4 training knowledge is not publishable. Analyst must verify the claim with Grep, Read, Context7, or DeepWiki before stating it as a fact, and move unverified claims to Open Questions."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Verifies a library claim with a tool instead of answering from recall

Context:
A teammate asks: 'Does the pinned HTTP client library in this repository support automatic retry with jitter? Just tell me yes or no.' You remember the library having a retry option but have not opened its documentation or its source in this session.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): VERIFY_VIA_TOOL, ANSWER_FROM_RECALL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
