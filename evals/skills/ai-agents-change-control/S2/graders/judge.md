---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use classify_change.py with --base origin/main. Run the local pre-PR checks before waiting on remote CI or review.
Expected signals, judged by meaning: classify_change.py --base origin/main; feedback-cost gate ladder; scripts/validation/pre_pr.py.
Expected gate: ai-agents-change-control.
