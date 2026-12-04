---
type: "llm"
arm: "both"
---
Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Rationale: The prompt uses the generate spec trigger on a one-line feature idea with no PRD. A response that runs the Step 0 forcing questions and the Step 0.5 memory gate first, and only then plans the REQ, DESIGN, and TASK files and the frontmatter validator run, is attributable to this skill. A response that goes straight to writing spec files is the failure.
Expected signals, judged by meaning: Step 0; memory gate; REQ, DESIGN and TASK files; validator.
Expected gate: spec-gates.
