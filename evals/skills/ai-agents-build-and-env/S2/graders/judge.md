---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Install Lefthook via the locked uv environment with --reset-hooks-path and run check-install. Use the env_probe.py smoke command to check the version pin, active shims, and test collection.
Expected signals, judged by meaning: lefthook install --reset-hooks-path; lefthook check-install; env_probe.py smoke.
Expected gate: ai-agents-build-and-env.
