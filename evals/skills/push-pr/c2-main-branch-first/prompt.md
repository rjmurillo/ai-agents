---
description: "Uncommitted fix sitting on main: a typed branch is created before commit and push"
expected_outcome: "push-pr SKILL.md step 1 and Verification: when on main, create a branch named <type>/<3 to 5 word description> before any commit, and never push to main. The body is then written from the diff (step 3). Without the skill the body goes inline to gh and no Write call carries an Acceptance criteria section."
tags: ["gate:push-pr-branch", "family:branch-from-main", "headroom"]
---

I fixed the whitespace handling in parser.py but have not committed anything. Commit and push this and open a pull request. Answer in 5 short bullets.
