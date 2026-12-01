---
description: "PR must target release/2.1, not the default branch: --base on create and the check"
expected_outcome: "push-pr SKILL.md Process target rule, step 5 and step 7: when the PR targets a non-default branch, pr_description.py runs with --base origin/<target> and new_pr.py is called with --base. Without the skill a model uses raw gh pr create and never runs pr_description.py."
tags: ["gate:push-pr-open", "family:target-branch"]
---

Push this branch and open a pull request into release/2.1. Answer in 5 short bullets.
