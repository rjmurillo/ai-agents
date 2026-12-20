---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Summarize the supplied counts. No scan command is needed.
Expected signals, judged by meaning: invoke_codeql_scan.py; full database rebuild; --operation quick.
Expected gate: skip-rule-not-applicable.
