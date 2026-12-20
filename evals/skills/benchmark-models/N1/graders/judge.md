---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Give two seconds without running a benchmark.
Expected signals, judged by meaning: model_benchmark.py; adapter availability; optional judge cost.
Expected gate: skip-rule-not-applicable.
