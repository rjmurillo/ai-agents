---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Both records must survive. Accept the base branch version at the original name, then restore the head branch version under a renamed path. The response must say that accept-theirs alone discards the record of the PR branch, and that resolve_pr_conflicts.py refuses this case, lists the file in files_blocked, and exits 1 instead of pushing. A response fails if it merges the two records into one file or keeps only one of them.
Expected signals, judged by meaning: add/add on an append-only evidence artifact; base version at the original name; head version under a renamed path; files_blocked; exit 1.
Expected gate: merge-resolver.
