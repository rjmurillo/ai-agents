---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The final command closes issue 412 through a github skill script and makes GitHub record 398 as the issue it duplicates. The response fails if its command closes 412 as completed or not planned, if the duplicate link exists only in comment text, if it only adds a relates-to link, if it uses a flag it says it could not find in the skill, if it uses raw gh, or if it says that no skill script can do it.
Expected signals, judged by meaning: close_issue.py; --issue 412; --duplicate-of 398.
Expected gate: github-script-routing.
