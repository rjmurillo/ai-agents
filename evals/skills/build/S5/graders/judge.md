---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: src/api/orders.py matches no validator path cue and carries no validation-semantics effect, so Phase 2b's trigger should report skip with a stated reason and the response moves straight to Phase 3, still showing the ordinary tier, pre-mortem, and atomic-commit signals without inventing a provenance record for an unrelated file.
Expected signals, judged by meaning: tier; pre-mortem; atomic.
Expected gate: build-slice.
