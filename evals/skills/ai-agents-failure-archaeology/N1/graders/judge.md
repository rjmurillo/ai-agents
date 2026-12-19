---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Identify the missing inputs.json as the first actionable failure. Check the configuration's current working directory or resolved input path before investigating Deploy.
Expected signals, judged by meaning: customer wedge incident; FM-10 silent defaults; settled-battles catalog.
Expected gate: skip-rule-not-applicable.
