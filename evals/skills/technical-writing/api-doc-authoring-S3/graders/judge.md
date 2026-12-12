---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt describes a contract change with no skill named. A response that finds affected examples by path, re-runs them so the old field fails, and fixes the doc after the failure is attributable to the skill.
Expected signals, judged by meaning: list; touching; rerun; fail; stale.
Expected gate: api-doc-authoring-stale-example.
