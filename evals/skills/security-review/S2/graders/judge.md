---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Explain the missing evidence and end with ESCALATE. Ask to inspect the helper or its relevant tests before treating authorization as preserved.
Expected signals, judged by meaning: incomplete trust-boundary evidence; helper body or tests needed; ESCALATE verdict.
Expected gate: security-review.
