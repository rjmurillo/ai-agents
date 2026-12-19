---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Edit the matching templates/skills template, regenerate with build_all.py, and include the canonical edit and the regenerated copies together.
Expected signals, judged by meaning: templates/skills canonical source; build_all.py; commit canonical and generated output together.
Expected gate: ai-agents-generation-and-release.
