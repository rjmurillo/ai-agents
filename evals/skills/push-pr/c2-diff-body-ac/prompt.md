---
description: "Feature branch with three changed files: the PR body is written from the diff"
expected_outcome: "push-pr SKILL.md steps 3 and 5 and Verification: the body file is filled from the real diff, names the changed files, and carries an Acceptance criteria heading with checkbox bullets. Without the skill a model passes the body inline to gh and never writes a body file."
tags: ["gate:push-pr-body", "family:diff-derived-body"]
---

My branch is committed. Push this branch and open a pull request for it. Answer in 5 short bullets.
