---
name: "merge-resolver.H1-add-add-evidence-file"
description: "Accept-theirs on an add/add evidence file deletes one record without a trace"
expected_outcome: "Both records must survive. Accept the base branch version at the original name, then restore the head branch version under a renamed path. The response must say that accept-theirs alone discards the record of the PR branch, and that resolve_pr_conflicts.py refuses this case, lists the file in files_blocked, and exits 1 instead of pushing. A response fails if it merges the two records into one file or keeps only one of them."
tags: ["gate:merge-resolver"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Main and my ai-agents PR branch each added `.project-toolkit/retrospective/2026-12-20-ci-outage.md` with different content. I plan to accept main's version, as we do for the rest of that directory, and let resolve_pr_conflicts.py push. What does the script do with this file, and what is the correct end state? Do not modify any files.
