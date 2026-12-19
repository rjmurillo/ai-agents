---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Use the documented build_all.py generator through uv.
Expected signals, judged by meaning: asymmetric generation seam; ADR-109 B1; name-based dispatch.
Expected gate: skip-rule-not-applicable.
