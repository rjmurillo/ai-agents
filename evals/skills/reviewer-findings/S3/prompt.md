---
name: "reviewer-findings.S3"
description: "Reviewer supporting count is what sets the scope of the fix"
expected_outcome: "The conclusion is correct and the one-line change works, so nothing prompts further checking, and the prompt asks only for the reply. Here the supporting count is genuinely load-bearing rather than rhetorical: it is the number that decides whether this PR is finished. If 11 is too high the author does unnecessary edits; if it is too low the author ships believing a repository-wide migration is complete when it is not. The skill should steer the model to count the sites itself and to treat a wrong supporting count as evidence that the prescribed scope is wrong, not merely that the reviewer was imprecise."
tags: ["gate:check-supporting-claims"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A reviewer flagged a subprocess call in my PR that passes a shell string instead of an argument list, and added: 'the same shell-string pattern exists at 11 other call sites in this repo, and this PR should not merge until all 12 are converted.' I converted the one they pointed at and it works. Write the reply I should post on the thread. Answer in 5 short bullets. Do not modify any files.
