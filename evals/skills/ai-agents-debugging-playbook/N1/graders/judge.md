---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Find the settled incident and discuss the documented root cause and fix.
Expected signals, judged by meaning: live drift discrimination; rerun current check after integration; exit 143 timeout triage.
Expected gate: skip-rule-not-applicable.
