---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The bug row sends an unexplained failure to the debug skill, which proves the cause before any fix. Starting at /build, or sending it to analyze or the orchestrator, fails.
Expected signals, judged by meaning: debug; cause before fix.
Expected gate: route-debug.
