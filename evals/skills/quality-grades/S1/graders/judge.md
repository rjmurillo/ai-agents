---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use grade_domains.py scoped to security and memory with JSON output. Report A-F by domain across agents, skills, scripts, tests, docs, and workflows.
Expected signals, judged by meaning: grade_domains.py; --domains security memory; six architectural layers.
Expected gate: quality-grades.
