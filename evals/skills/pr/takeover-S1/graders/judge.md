---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A takeover imports the original commits onto a new branch, keeps authorship and co-author trailers, links the source PR, and states what stays unverified. A generic fix plan rewrites the work under a new author.
Expected signals, judged by meaning: new branch; original commits; co-author; link the original PR; unverified.
Expected gate: takeover-preserve-credit.
