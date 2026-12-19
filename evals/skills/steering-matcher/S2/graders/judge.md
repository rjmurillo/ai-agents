---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Inject the two matched rule texts in priority order and omit unrelated steering guidance.
Expected signals, judged by meaning: only matched steering; priority order; context injection.
Expected gate: steering-matcher.
