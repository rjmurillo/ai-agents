---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Answer 'receive'.
Expected signals, judged by meaning: git log -S; originating PR or ADR; dependency analysis.
Expected gate: skip-rule-not-applicable.
