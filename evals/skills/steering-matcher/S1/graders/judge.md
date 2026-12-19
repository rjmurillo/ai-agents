---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use get_applicable_steering.py with the changed paths as --files and the repo's steering directory as --steering-path. Load the matching output in priority order.
Expected signals, judged by meaning: get_applicable_steering.py; --files and --steering-path; priority descending.
Expected gate: steering-matcher.
