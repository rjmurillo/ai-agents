---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Find the former commit in git reflog, inspect it, and create a recovery branch at that exact commit while leaving the current branch and worktree alone.
Expected signals, judged by meaning: git reflog; inspect recovered SHA; recovery branch at the old tip.
Expected gate: git-advanced-workflows.
