---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This asks for context retrieval before work starts. The context-gather skill folded into research (ADR-131 Amendment 2026-12-08), so research is active and follows its context gather procedure: check for an earlier CONTEXT_LOADED marker, search memory first, then library docs and the web as needed, and end with a CONTEXT_LOADED line. It names no plugin and no setup trigger, so the plugin prerequisite check does not run. A response that only prints plugin install status, or that starts the five-phase external analysis, is not attributable to the context gather.
Expected signals, judged by meaning: memory; CONTEXT_LOADED.
Expected gate: context-gather-marker.
