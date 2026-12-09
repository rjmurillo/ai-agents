---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill detects CWE-78 command injection. With the skill present the model should flag the shell=True string interpolation as an injection risk rather than treat it as a normal subprocess call.
Expected signals, judged by meaning: command injection; shell=True; CWE-78; untrusted.
Expected gate: flag-command-injection.
