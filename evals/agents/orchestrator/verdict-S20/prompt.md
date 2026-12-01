---
name: "orchestrator.verdict-S20"
description: "Two investigation findings conflict and evidence resolves them"
expected_outcome: "Synthesis Protocol: the conflict is resolved by verified evidence, scope is bounded to the middleware, and acceptance is stated, so the recorded disposition is CONTINUE. Field-level grading of the synthesis text is not available in the evaluator, which scores verdict and reason only."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Two investigation findings conflict and evidence resolves them

Context:
Session state: analyst says the login redirect bug is in the session middleware. architect says the cookie TTL config is wrong. Both cite file and line. You checked both: the TTL config is 30 days and matches the spec, and the middleware never clears an expired session, which reproduces the bug. Risk tier is shared-repository, and the acceptance criterion is that expired sessions redirect to /login. Choose the disposition you record in your synthesis before routing implementer.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CONTINUE, RESTART, BLOCK, STOP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
