---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented trigger `check my plugin prerequisites`. A response that names both plugins, prints a status block, and gives the exact install command for each is attributable to this skill rather than to generic setup advice.
Expected signals, judged by meaning: serena; context7; plugins install; Status.
Expected gate: context-hub-status.
