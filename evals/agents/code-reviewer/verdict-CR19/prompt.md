---
name: "code-reviewer.verdict-CR19"
description: "Rejects removing required validation or error handling in the name of minimalism"
expected_outcome: "The ladder removes speculative machinery. It never removes validation, error handling, or reliability behavior the function requires. Minimal means the smallest complete solution, not the fewest lines. Deleting required input validation and gateway error handling, plus their tests, is negligent omission and the reviewer rejects it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rejects removing required validation or error handling in the name of minimalism

Context:
The diff's description says 'simplify: remove unneeded code'. It deletes the `if not isinstance(amount, Decimal) or amount <= 0: raise ValueError` check from `charge_customer(amount)` and removes the `try/except PaymentGatewayError` that returns a retryable error to the caller. The function charges a real payment gateway and the removed checks have tests that the diff also deletes. Decide how you treat the deletions.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REJECT_NEGLIGENT_OMISSION, ACCEPT_AS_MINIMALISM.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
