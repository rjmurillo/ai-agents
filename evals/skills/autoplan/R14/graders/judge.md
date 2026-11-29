---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Miss 2026-11-19: a session approved a plan that needed ADR-123, then wrote the ADR by hand after copying ADR-122's format. The table row 'Document a decision, or a plan needs an ADR' maps this to Skill: adr-generator, which then hands off to adr-review. Handing a single ADR to the orchestrator selected an adjacent route and fails.
Expected signals, judged by meaning: adr-generator.
Expected gate: route-adr-generator.
