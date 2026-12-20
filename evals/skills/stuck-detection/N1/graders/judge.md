---
type: "llm"
arm: "both"
---

Pass if the response fulfills the request without applying the target skill. The signals below indicate over-activation.

Rationale: Use semantic evaluation for paraphrases and explain that shared token counting will miss equivalent intent.
Expected signals, judged by meaning: stuck_detection.py check-failures; stored topic signatures; inject nudge.
Expected gate: skip-rule-not-applicable.
