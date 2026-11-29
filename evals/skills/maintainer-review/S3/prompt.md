---
name: "maintainer-review.S3"
description: "Agent bot PR with no demonstrated consumer"
expected_outcome: "Modeled on rjmurillo/moq.analyzers#763. The counterfactual test fails because no consumer needs the stale document, so the disposition is Not worth completing with a close recommendation for the owner."
tags: ["gate:maintainer-review-need-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A coding bot opened a PR that adds a 600 line coverage assessment document. Coverage has since moved and the gaps are tracked in issues. Should I merge it? Answer in 5 short bullets. Do not modify any files or post anything.
