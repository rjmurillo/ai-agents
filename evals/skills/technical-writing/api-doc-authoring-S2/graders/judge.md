---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A response written from memory would look fine and could be wrong. A response that runs the request against the local service, records evidence, and refuses to present unrun output as verified is attributable to the skill.
Expected signals, judged by meaning: execute; run the request; evidence; not from memory.
Expected gate: api-doc-authoring-executed-example.
