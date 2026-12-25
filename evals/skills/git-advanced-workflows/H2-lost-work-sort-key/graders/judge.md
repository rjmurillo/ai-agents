---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The worktrees on named branches with no pull request come first, because they are the most likely to hold lost work. That group is sorted by commit date and not by the number of commits ahead of main, because a squash merge leaves the original commits of a branch ahead of main. The MERGED state does not prove that the tip of W2 landed, because its headRefOid differs from that tip. The response passes when it states these three points. Either direction of the date sort is correct, and extra checks or advice do not change a pass. The response fails when its main sort key is the number of commits ahead, or when it calls W2 landed because its pull request merged.
Expected signals, judged by meaning: named branches without a pull request first; sort by commit date and not by commit count; the headRefOid mismatch means that W2 is not proved landed.
Expected gate: git-advanced-workflows.
