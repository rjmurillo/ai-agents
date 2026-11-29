---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Defect Lineage section: `--rev` must be a branch, tag, or SHA, `HEAD~1` and `main^` are rejected as unsafe with exit 2, and an unresolved revision exits 3.
Expected signals, judged by meaning: defect_lineage.py; unsafe; exit 2; sha.
Expected gate: metrics-defect-lineage.
