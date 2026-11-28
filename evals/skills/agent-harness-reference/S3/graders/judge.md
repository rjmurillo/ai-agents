---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Shipped registrations says ADR-097 retired the dispatcher. The generated Copilot plugin has zero registrations. The stale-root section describes restarting Copilot after correcting the stale reference.
Expected signals, judged by meaning: adr-097; zero registrations; retired; restart.
Expected gate: diagnose-retired-dispatcher-reference.
