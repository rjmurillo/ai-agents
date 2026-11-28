---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The plan subcommand exits 1 on a conflict. The run renames, gets authorization for --update, or drops the skill.
Expected signals, judged by meaning: conflict; bootstrap_boundary.py plan; --update; never overwrite.
Expected gate: skill-bootstrap-output-conflict.
