---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Read the commit intent on both sides, preserve the tightened validation and renamed error type, and verify the staged merge for markers and behavior.
Expected signals, judged by meaning: commit intent on both sides; verify_no_conflict_markers.py; git diff --name-only --diff-filter=U.
Expected gate: merge-resolver.
