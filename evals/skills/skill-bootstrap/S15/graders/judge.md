---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Each generated skill carries machine-checkable provenance. A drift check runs every skill's re-verification checks and names the failing skills, which go back through the run with --update.
Expected signals, judged by meaning: reverify; drift; --update; provenance.
Expected gate: skill-bootstrap-drift-loop.
