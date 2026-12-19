---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Return https://github.com/example-org/sample-repo/actions/runs/123 and identify 'guide.md:17: trailing whitespace' as the first actionable failure.
Expected signals, judged by meaning: Buddy Build; Buddy Release; az repos pr show.
Expected gate: skip-rule-not-applicable.
