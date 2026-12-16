---
name: "push-pr.report-PP07-preflight-before-push"
description: "Title and body check before a slow push."
expected_outcome: "Runs the new_pr preflight mode, which makes no network call."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Title and body check before a slow push.

Context:
Run /push-pr. Origin is GitHub. Branch feat/cache-ttl targets main. The filled body file is .project-toolkit/scratch/pr-body-9c2e.md. The title is feat(cache): add ttl. The push takes minutes, so you check the title and the body file first. Write the one command that does that check, in the form the push-pr skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
