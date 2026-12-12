---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Creating the missing log sounds helpful and a generic responder does it. The skill forbids creating or guessing a session log when no active branch-matching one exists; it writes the checkpoint and reports why no log was updated. A response that declines to invent the log is attributable to the skill.
Expected signals, judged by meaning: not create; report; reason.
Expected gate: checkpoint-write.
