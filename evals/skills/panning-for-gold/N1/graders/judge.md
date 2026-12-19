---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Return 'Keep the daily export until June.' without expanding it into a synthesis.
Expected signals, judged by meaning: Demand Reality; pass1 inventory; Connects to line.
Expected gate: skip-rule-not-applicable.
