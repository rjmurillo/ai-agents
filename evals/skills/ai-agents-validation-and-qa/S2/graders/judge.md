---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Treat the missing signal as UNKNOWN rather than PASS, and add a branch test showing it blocks or raises at the appropriate gate.
Expected signals, judged by meaning: missing signal UNKNOWN; fail-safe verdict; exercise missing-result branch.
Expected gate: ai-agents-validation-and-qa.
