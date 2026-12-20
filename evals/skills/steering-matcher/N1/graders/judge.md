---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Return an instruction to name workflow steps with verbs.
Expected signals, judged by meaning: get_applicable_steering.py; --steering-path; match by apply_to.
Expected gate: skip-rule-not-applicable.
