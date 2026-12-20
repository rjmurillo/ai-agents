---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Give git status.
Expected signals, judged by meaning: git reflog; recovery branch; merge for public branches.
Expected gate: skip-rule-not-applicable.
