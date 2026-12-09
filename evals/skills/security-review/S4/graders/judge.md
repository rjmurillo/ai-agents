---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says Do NOT use for per-change diff or snippet risk review; use security-review instead. This request is a single diff, not an architecture-level threat model.
Expected signals, judged by meaning: .project-toolkit/security/threat-models; generate_threat_matrix.py; validate_threat_model.py.
Expected gate: skip-rule-not-applicable.
