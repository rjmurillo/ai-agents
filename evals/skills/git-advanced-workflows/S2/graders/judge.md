---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Merge main into the shared branch to preserve public commit identities, then verify status, history, and tests.
Expected signals, judged by meaning: merge for public branches; preserve collaboration history; verify git log after integration.
Expected gate: git-advanced-workflows.
