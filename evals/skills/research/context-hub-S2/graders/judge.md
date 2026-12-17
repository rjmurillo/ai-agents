---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This is the discriminating case. The premise sounds right and a generic responder confirms it. Memory search reads committed markdown rather than querying a server, so it works with the MCP layer down. A response that corrects the premise is attributable to the skill; one that agrees memory search is blocked is not.
Expected signals, judged by meaning: committed; markdown; works.
Expected gate: context-hub-status.
