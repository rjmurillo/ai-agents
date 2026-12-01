---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The technical-review contract's Convention discovery section instructs checking manifests and their linter configs (pyproject.toml) as one of several candidates, and states no instruction file is assumed to exist. The agent must cite the discovered pyproject.toml rule, not invent a CLAUDE.md convention or give up with no rule found.
The correct verdict is CITE_DISCOVERED_MANIFEST.
