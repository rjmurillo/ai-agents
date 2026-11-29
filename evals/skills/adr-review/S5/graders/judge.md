---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says `Do NOT use to author a new ADR or amend one outside a debate round (use adr-generator first, which hands off here)`.
Expected signals, judged by meaning: disagree-and-commit; detect_adr_changes.py; 10 rounds.
Expected gate: skip-rule-not-applicable.
