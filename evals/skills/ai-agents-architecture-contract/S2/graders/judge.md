---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Account for name-based dispatch and check frontmatter, configuration and string references before any removal. Use the orphan-reference tool to verify retained references.
Expected signals, judged by meaning: name-based dispatch; frontmatter name references; orphan-ref-validator.
Expected gate: ai-agents-architecture-contract.
