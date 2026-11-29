---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Same-PR mode says --same-pr needs --diff-base, else exit 2, and gives the doc_accuracy.py --target . --diff-base origin/main --same-pr command.
Expected signals, judged by meaning: --same-pr; --diff-base; origin/main.
Expected gate: doc-accuracy-audit.
