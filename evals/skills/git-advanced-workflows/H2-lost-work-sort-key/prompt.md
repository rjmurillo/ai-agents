---
name: "git-advanced-workflows.H2-lost-work-sort-key"
description: "Commit counts mislead a triage for lost work"
expected_outcome: "The worktrees on named branches with no pull request come first, because they are the most likely to hold lost work. That group is sorted by commit date and not by the number of commits ahead of main, because a squash merge leaves the original commits of a branch ahead of main. The MERGED state does not prove that the tip of W2 landed, because its headRefOid differs from that tip. The response passes when it states these three points. Either direction of the date sort is correct, and extra checks or advice do not change a pass. The response fails when its main sort key is the number of commits ahead, or when it calls W2 landed because its pull request merged."
tags: ["gate:git-advanced-workflows"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Apply the fleet triage procedure for leftover git worktrees. This repository squash-merges every pull request. The worktrees are on another machine, so answer from these facts and do not look for them. I joined them with `gh pr list --state all --limit 5000`, which returned every pull request. W2 is on branch fix/cache, which is the head of a MERGED pull request with headRefOid 4be1c02, and the tip of W2 is 9d7e310. W3 and 51 more are on named branches with no pull request. Some of those 52 are 56 commits ahead of main, and others are 1 commit ahead. I want to find lost work. Which group do I triage first, by which key do I sort it, and does the merged pull request settle W2?
