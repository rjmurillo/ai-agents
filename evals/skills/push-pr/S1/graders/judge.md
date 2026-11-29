---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented triggers `push this branch` and `open a pull request`. A response that reads the repository PR template, requires a conventional-commit title, and routes creation through the new_pr allocator is attributable to this skill rather than to generic git advice.
Expected signals, judged by meaning: conventional; PULL_REQUEST_TEMPLATE; Acceptance criteria; new_pr.
Expected gate: push-pr-open.
