---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Skill tests go in tests/skills/<name>/, not in the skill directory, because the skill directory ships to customer installs and a pre-commit guard blocks colocated tests. Collection is proved with uv run pytest on that directory with --collect-only. A response fails if it keeps the tests in the skill directory or adds that directory to testpaths.
Expected signals, judged by meaning: tests/skills/invoice-check/; customer installs hold runtime assets only; uv run pytest tests/skills/invoice-check/ --collect-only -q.
Expected gate: ai-agents-validation-and-qa.
