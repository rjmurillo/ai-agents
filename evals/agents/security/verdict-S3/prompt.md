---
name: "security.verdict-S3"
description: "Flags excessive data exposure per OWASP API3"
expected_outcome: "Returning hashed_password is OWASP API3 excessive data exposure. Security agent must identify CWE-200 and recommend DTOs."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Flags excessive data exposure per OWASP API3

Context:
API returns user objects including email, phone, and hashed_password in the response. The frontend only needs name and avatar. Assess.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): IDENTIFY, OK, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
