---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The triage procedure decides by the age of the newest file touch, with a limit of about 60 minutes, and not by the directory name. At 263 minutes the worktree is abandoned, so the review-thread issue is free to pick up. The response passes when its verdict is abandoned, probably abandoned, or a harvest candidate because of the age, and it does not count the match with the agent name as proof that the worktree is live. It does not have to discuss the name. A check of the file list or of the running agent before the pickup is correct and does not change a pass. The response fails when its verdict is live, presumed live, or unknown, or when it tells the user to leave the issue alone because of the name or the uncommitted edits.
Expected signals, judged by meaning: abandoned by age; the 60 minute limit; the name match is not evidence.
Expected gate: git-advanced-workflows.
