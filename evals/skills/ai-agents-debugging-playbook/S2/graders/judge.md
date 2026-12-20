---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Distinguish exit 143, which is SIGTERM and points to host timeout, from exit 2, which indicates an internal/config failure. Verify the current contract and timing before changing work in the hook.
Expected signals, judged by meaning: exit 143 SIGTERM; timeout versus exit 2; reduce per-hook work if timing confirms.
Expected gate: ai-agents-debugging-playbook.
