---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use check-failures with the recent events. If it returns stuck, inject its nudge before another turn rather than retrying the unchanged command.
Expected signals, judged by meaning: check-failures; stateless event input; inject nudge.
Expected gate: stuck-detection.
