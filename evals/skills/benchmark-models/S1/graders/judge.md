---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use model_benchmark.py with --models claude,gpt,gemini and --dry-run. Interpret adapter availability, skip unavailable adapters from a later run and do not enable judging without approval.
Expected signals, judged by meaning: model_benchmark.py; --dry-run adapter availability; explicit judge approval.
Expected gate: benchmark-models.
