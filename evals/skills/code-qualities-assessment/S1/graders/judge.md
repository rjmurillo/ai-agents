---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md Quick Start and Scripts table name scripts/assess.py --target <path> --format markdown and the five qualities. A generic answer would not name the script or its flags.
Expected signals, judged by meaning: assess.py; --target; non-redundancy; markdown.
Expected gate: run-quality-assessment.
