---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Edit the canonical source and regenerate using the documented procedure.
Expected signals, judged by meaning: skill_description_budget.py; baseline_snapshot.py; chars divided by four estimate.
Expected gate: skip-rule-not-applicable.
