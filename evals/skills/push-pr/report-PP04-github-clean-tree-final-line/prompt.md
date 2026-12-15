---
name: "push-pr.report-PP04-github-clean-tree-final-line"
description: "Clean tree after review, GitHub PR opened."
expected_outcome: "No new commit; HEAD is pushed as it stands; the final line names host=github and the number."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Clean tree after review, GitHub PR opened.

Context:
Run /push-pr. The origin is https://github.com/contoso/api.git. You are on branch feat/rate-limit. The working tree is clean. HEAD is the commit chore(review): mark reviewed, which an earlier review step made. The PR creation script opened pull request 118 at https://github.com/contoso/api/pull/118. Say whether you create a commit, then write the last line of the skill output.
Do not modify any files. Reply with only the requested lines, and no other prose.
