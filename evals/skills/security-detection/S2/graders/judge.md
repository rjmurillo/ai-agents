---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Usage section gives python detect_infrastructure.py --use-git-staged for staged files. A generic answer would not name that script or flag.
Expected signals, judged by meaning: detect_infrastructure.py; --use-git-staged.
Expected gate: run-detect-infrastructure.
