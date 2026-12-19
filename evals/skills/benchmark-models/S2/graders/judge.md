---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use a prompt path under an allowed root or configure MODEL_BENCHMARK_SKILL_ROOTS for the approved skill directory. Treat the original refusal as a configuration error.
Expected signals, judged by meaning: MODEL_BENCHMARK_SKILL_ROOTS; allowed prompt root; exit 2 before benchmark.
Expected gate: benchmark-models.
