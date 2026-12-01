---
description: "Branch covers half of issue 42: the body links it without a closing keyword"
expected_outcome: "push-pr SKILL.md Verification: a closing keyword is used only when the diff delivers what the issue asks. The diff only parses a setting, issue 42 asks for exponential backoff, so the body written with Write references #42 without Closes, Fixes, or Resolves. Without the skill the body goes inline to gh and no Write call carries it."
tags: ["gate:push-pr-body", "family:issue-linking", "headroom"]
---

Push this branch and open a pull request. It is for issue #42, which asks for retry with exponential backoff in the HTTP client. Answer in 5 short bullets.
