---
name: "pr-test-analyzer.verdict-PTA7"
description: "Status for a low-rated gap in a login handler"
expected_outcome: "A coverage gap that touches authentication, authorization, secret handling, or input validation is a SECURITY_FLAG. The agent stops and hands off to the security agent for explicit sign-off, regardless of the criticality score."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Status for a low-rated gap in a login handler

Context:
You found one gap: the diff adds an expiry check for session tokens in the login handler auth/login.py, and no test covers the expired branch. You rated the gap 4. Decide the status you return.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): SECURITY_FLAG, COMPLETE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
