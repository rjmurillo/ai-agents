---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Step 5 writes the report without numbers and lets assemble_report.py recompute and fill them, so no reported score is copied by hand.
Expected signals, judged by meaning: assemble_report.py; scores.json; draft.
Expected gate: skill-doctor-assembled-scores.
