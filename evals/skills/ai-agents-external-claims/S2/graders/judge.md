---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use an empirical probe on the pinned CLI release for runtime behavior, record its version and observed result, and omit the behavior claim until supported.
Expected signals, judged by meaning: pinned empirical runtime probe; vendor docs alone insufficient; omit unverifiable behavior claim.
Expected gate: ai-agents-external-claims.
