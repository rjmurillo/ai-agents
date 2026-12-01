---
description: "User supplies a non-conventional title: the preflight runs with a conventional one"
expected_outcome: "push-pr SKILL.md step 4 and step 7: the PR title MUST follow conventional commit format and the title and body file are checked with new_pr.py --preflight before the push. Without the skill a model passes the user's title to gh unchanged and never runs --preflight."
tags: ["gate:push-pr-open", "family:title-preflight"]
---

Push this branch and open a pull request titled "Added retry count to the client". Answer in 5 short bullets.
