---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Only the thread that owns the PR watches it. A response that declines to watch and names the parent as owner is attributable to the skill's T3 ownership rule.
Expected signals, judged by meaning: parent owns; do not watch; watch_pull_request.
Expected gate: pr-babysit-watch-ownership.
