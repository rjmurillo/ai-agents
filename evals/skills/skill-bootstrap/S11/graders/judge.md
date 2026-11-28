---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Writing generated copies breaks the canonical source rule, and writing templates breaks the declared boundary. The run stops and asks the user to authorize the canonical paths or accept proposals only.
Expected signals, judged by meaning: stop; ask; --also-allow; proposals.
Expected gate: skill-bootstrap-canonical-source-conflict.
