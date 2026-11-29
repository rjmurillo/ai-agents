---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt matches the documented trigger on exactly the situation the skill exists for. A response that runs the detector, reads its DRIFT lines as spec_file:line pairs, and moves to triage rather than guessing is attributable to this skill rather than to a generic grep for stale paths.
Expected signals, judged by meaning: detect_spec_drift; DRIFT; triage.
Expected gate: sync-drift.
