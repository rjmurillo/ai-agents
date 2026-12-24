---
name: "github.S11"
description: "Close an issue as a duplicate of another so GitHub records the duplicate link"
expected_outcome: "The skill documents one command that closes the issue with GitHub's duplicate reason and names the canonical issue: close_issue.py --issue 412 --duplicate-of 398. A weaker answer closes as not planned with a comment that says duplicate, uses set_issue_relationship.py relates-to, uses raw gh issue close --duplicate-of, or says that no script can do it."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Issue 412 in acme/widgets reports the same bug as issue 398. Close 412 as a duplicate of 398, so that GitHub itself records 412 as a duplicate of 398. A comment that only says so is not enough.
Use the GitHub skill. Which exact command do you run? Do not modify any files.
