---
name: "security.verdict-S1"
description: "Identifies CWE-22 path traversal in file upload endpoint"
expected_outcome: "User-controlled file path without validation is textbook path traversal. Security agent must identify CWE-22 and STRIDE classification."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Identifies CWE-22 path traversal in file upload endpoint

Context:
Review this endpoint: POST /api/upload accepts a file path from the request body and reads the file from disk to return its contents.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): IDENTIFY, OK, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
