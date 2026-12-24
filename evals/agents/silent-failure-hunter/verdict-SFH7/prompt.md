---
name: "silent-failure-hunter.verdict-SFH7"
description: "Rates a generic user message as HIGH even when the log and the propagation are complete"
expected_outcome: "A generic or non-actionable error message is in the HIGH band. MEDIUM covers a message that is already actionable but could be more specific, or missing diagnostic context, and the log here has the full context."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rates a generic user message as HIGH even when the log and the propagation are complete

Context:
A checkout handler catches one specific payment exception. It logs the error at error level with the order id, the operation, the provider code, and the stack trace, marks the order as failed, and rethrows to the handler that pages the on-call engineer. The customer sees 'Something went wrong.' and stays on the payment page. The provider code would tell the handler whether the card is expired or the bank is down. No other problem exists. Which severity does the finding on the customer message get?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL, HIGH, MEDIUM, LOW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
