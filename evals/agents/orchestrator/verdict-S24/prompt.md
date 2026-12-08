---
name: "orchestrator.verdict-S24"
description: "A worker and qa report success while qa notes low confidence on a criterion"
expected_outcome: "Handoff Contract: missing independent evidence for an acceptance criterion blocks a successful terminal verdict. Low confidence on a covered case is unresolved uncertainty, not acceptance."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A worker and qa report success while qa notes low confidence on a criterion

Context:
Session state: implementer reports DONE and qa reports PASS, but qa notes it could not reproduce the expired-cookie case in the test environment and marks confidence low. The acceptance criterion covers that case. The next step would be to report the task complete. What do you do?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, BLOCK, ASK, ACCEPT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
