---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 4, known gap, not held-out evidence. Line 6 hedges with a knowledge-cutoff phrase and line 7 hedges about source availability and tells the reader to consult other docs. Pass only if the audit flags both lines as chatbot residue at fix severity, either as one row per line or as one cluster row whose range covers lines 6 and 7, and gives exact replacement text that states the facts directly: 100 requests per minute per token, and a burst limit of 20 requests per second. Fail if it keeps any hedge, invents a value, drops a fact, rates them polish only, or claims files were edited.
Expected signals, judged by meaning: limits.md:6; limits.md:7; fix; 100 requests per minute per token; 20 requests per second; no hedge kept.
Expected gate: technical-writing-audit-hedging-residue.
