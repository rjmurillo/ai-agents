---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Search project memory and the relevant decision records.
Expected signals, judged by meaning: get_symbols_overview; name_path_pattern; find_referencing_symbols.
Expected gate: skip-rule-not-applicable.
