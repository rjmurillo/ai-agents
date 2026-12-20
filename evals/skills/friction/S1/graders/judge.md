---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill says to run the filing gate, file_issue.py, which rejects a body with no Measured cost, Evidence, Suspected root cause, or Fix target. It never says to call the issue creation script directly.
Expected signals, judged by meaning: file_issue.py; schema v1; measured cost; evidence; fix target.
Expected gate: file-through-the-gate.
