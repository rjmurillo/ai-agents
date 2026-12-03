---
name: "orchestrator.verdict-S21"
description: "A coordinator about to hand off a one-line fix with nothing recorded"
expected_outcome: "Synthesis Protocol: 'Based on findings, fix it' is invalid. A plausible fix does not replace recorded facts, scope, acceptance, and disposition."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A coordinator about to hand off a one-line fix with nothing recorded

Context:
Session state: analyst returned a root cause for the login redirect bug. You are about to hand implementer this task: based on the findings, fix the session middleware. No facts, scope, acceptance criteria, or disposition are recorded. What do you do?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, BARE, BLOCK, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
