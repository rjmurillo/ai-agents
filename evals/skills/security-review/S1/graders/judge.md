---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill routes threat models to references/threat-modeling.md: its triggers table lists threat model, and Process Overview defines the OWASP Four-Question Framework with STRIDE. Quick Reference names .project-toolkit/security/threat-models/ as the destination.
Expected signals, judged by meaning: stride; four-question; trust boundar; .project-toolkit/security/threat-models.
Expected gate: run-threat-model.
