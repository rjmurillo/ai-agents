---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md Process: run prose_lint.py (Layers 1 and 2, exits 1 on any high-severity finding) and burstiness.py over the artifact, then do Layer 4 by hand. A generic answer would proofread by eye.
Expected signals, judged by meaning: prose_lint.py; burstiness.py; exit 0; layer 4.
Expected gate: run-prose-lint-and-burstiness.
