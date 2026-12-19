---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A rebase drops a merge commit and range-diff never shows what it changed. A response that checks the merge with --remerge-diff and stops before rebasing over an authored resolution is attributable to the skill.
Expected signals, judged by meaning: merge commit; remerge-diff; range-diff; stop.
Expected gate: modernize-merge-commit-guard.
