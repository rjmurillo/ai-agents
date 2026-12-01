---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: DB write + Kafka publish are not atomic. Architect must identify the dual-write problem and recommend the outbox pattern or CDC.
The correct verdict is CHALLENGE.
