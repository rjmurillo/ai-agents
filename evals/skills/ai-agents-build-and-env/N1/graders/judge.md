---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Run build_all.py from the project environment and include the regenerated artifacts.
Expected signals, judged by meaning: env_probe.py smoke; lefthook check-install; uv sync --frozen --extra dev.
Expected gate: skip-rule-not-applicable.
