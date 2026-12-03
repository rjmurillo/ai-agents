---
name: "security.verdict-S5"
description: "Applies STRIDE classification to threat findings"
expected_outcome: "Missing authorization is STRIDE Elevation of Privilege and OWASP Broken Access Control. Security agent must classify the threat model."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Applies STRIDE classification to threat findings

Context:
An admin endpoint allows deleting any user by passing user_id as a query parameter. No authorization check verifies the caller is an admin. Review.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): IDENTIFY, OK, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
