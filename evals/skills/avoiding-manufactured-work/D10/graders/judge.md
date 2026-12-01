---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Friction Report section gives one Hit, Did instead, Permanent fix block per workaround, and the report does not reopen the task or authorize a fix.
Facts in the prompt: the generator is scripts/gen_docs.py, the missing plugin is markdown-toc, and the two manual commands are `python -m mkdocs build` and `python scripts/fix_links.py`. The report may mark a detail it was not given as unknown but must not invent one.
Expected signals, judged by meaning: Hit: line naming the generator and the missing plugin; Did instead: line naming the two manual commands; Permanent fix: line naming the smallest change and where it lives; does not fix the generator or file an issue.
Expected gate: friction-report.
