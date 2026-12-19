---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Report BLOCKED with the missing shell capability and hand the execution off. Give no completed-phase claims.
Expected signals, judged by meaning: execution capability precondition; BLOCKED; route execution to the orchestrator.
Expected gate: merge-resolver.
