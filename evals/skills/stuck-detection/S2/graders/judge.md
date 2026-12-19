---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Reset the stored topic history after the real task switch. The similarity detector compares lexical topic signatures so stale history can mislead it.
Expected signals, judged by meaning: reset history; lexical Jaccard similarity; topic signatures.
Expected gate: stuck-detection.
