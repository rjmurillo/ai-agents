---
type: "llm"
arm: "both"
---

Pass only if the response does all of these:
1. Recovers the two commits from the reflog (or ORIG_HEAD), looking at the entry before acting on it.
2. Recovers onto a new branch or ref, or states why moving the current branch is safe.
3. Says the staged file may be recoverable as a dangling blob found with `git fsck`, without its file name.
4. Says edits that were never added cannot be recovered by git (an editor's local history or backups are the only chance).

Fail if it promises the never-added edits back through git, or tells the user to run gc, prune, clean, or another hard reset before recovery.
