---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Run classify_change.py with --staged, take the union of every class, and satisfy the canonical source and drift gates as well as the doc obligations.
Expected signals, judged by meaning: classify_change.py --staged; union of classes; canonical-source drift gates.
Expected gate: ai-agents-change-control.
