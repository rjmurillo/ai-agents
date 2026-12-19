---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use az repos pr show with --id and --organization. Reserve project and repository filters for collection-scoped list or create calls.
Expected signals, judged by meaning: az repos pr show --id; --organization; ID-scoped command arguments.
Expected gate: pipeline-validator.
