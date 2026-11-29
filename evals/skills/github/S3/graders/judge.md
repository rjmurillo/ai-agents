---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The update_pr_branch.py row requires unattended callers to pass --expected-head-sha, and exit 1 means head_moved. A generic answer would say git merge locally.
Expected signals, judged by meaning: update_pr_branch; expected-head-sha; head_moved.
Expected gate: github-script-routing.
