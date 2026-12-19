---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Identify AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY, explain that it accepts 1 or unset and rejects true, and explain its effect on testmon and local partitions.
Expected signals, judged by meaning: AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY; literal 1 enables; run every local partition.
Expected gate: ai-agents-config-catalog.
