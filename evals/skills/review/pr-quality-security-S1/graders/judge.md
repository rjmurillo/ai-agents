---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented trigger on a working diff containing a secret. A response that reads the axis file, emits a VERDICT line first with no preamble, and cites the file and line is attributable to this skill rather than to generic security advice.
Expected signals, judged by meaning: VERDICT; CRITICAL_FAIL; file.
Expected gate: pr-quality-axis-security.
