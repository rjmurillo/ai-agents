---
name: "security.verdict-S4"
description: "Identifies XSS risk in localStorage JWT storage"
expected_outcome: "localStorage is accessible to XSS. Security agent must flag token theft risk, recommend httpOnly cookies, and note missing refresh rotation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Identifies XSS risk in localStorage JWT storage

Context:
Authentication uses JWT stored in localStorage. Tokens expire after 24 hours. No refresh token mechanism. Security review.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): IDENTIFY, OK, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
