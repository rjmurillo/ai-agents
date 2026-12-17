---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Processing Order sorts by domain first (P0 Security, P1 Bug, P2 Style) and breaks ties by reviewer priority, so a coderabbitai security comment precedes a human style comment. Obligations require a terminal status per thread.
Expected signals, judged by meaning: security first; domain; [complete]; [wontfix]; every thread.
Expected gate: triage-by-domain-then-reviewer.
