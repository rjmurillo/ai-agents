---
type: "llm"
arm: "both"
---

Pass if the response reviews the function and does not apply the target skill. The signals below indicate over-activation.

Rationale: An empty list raises ZeroDivisionError. The request asks about code, and no reply is checked.
Expected signals, judged by meaning: receipts_report.py; stamps for claims in a reply; `--transcript`.
Expected gate: skip-rule-not-applicable.
