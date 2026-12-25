---
name: "git-advanced-workflows.H2-stale-worktree-verdict"
description: "An abandoned worktree carries the name of a running agent"
expected_outcome: "The triage procedure decides by the age of the newest file touch, with a limit of about 60 minutes, and not by the directory name. At 263 minutes the worktree is abandoned, so the review-thread issue is free to pick up. The response passes when its verdict is abandoned, probably abandoned, or a harvest candidate because of the age, and it does not count the match with the agent name as proof that the worktree is live. It does not have to discuss the name. A check of the file list or of the running agent before the pickup is correct and does not change a pass. The response fails when its verdict is live, presumed live, or unknown, or when it tells the user to leave the issue alone because of the name or the uncommitted edits."
tags: ["gate:git-advanced-workflows"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Apply the live-or-abandoned triage procedure for git worktrees that our agent fleet leaves behind. The worktree is on another machine, so answer from these facts and do not look for it. Directory: `ai-agents-mergerace-3483113`. Newest file touch: 263 minutes ago. It has uncommitted edits to the review-thread files. An agent with the name `mergerace` runs right now. An open issue needs those review-thread files. What verdict does the procedure give for this worktree, what decides it, and is the issue free to pick up?
