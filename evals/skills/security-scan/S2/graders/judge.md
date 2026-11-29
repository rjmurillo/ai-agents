---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This is the skill's documented trigger phrasing. The skill body should steer the model toward a CWE-78 injection scan focused on shell and subprocess sinks.
Expected signals, judged by meaning: command injection; CWE-78; shell; subprocess.
Expected gate: run-injection-scan.
