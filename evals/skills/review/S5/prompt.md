---
name: "review.S5"
description: "Writing the code is not a review"
expected_outcome: "The request asks for new code, not a review of a finished diff. A response that starts Stage-1 spec compliance or local axis 2 is applying the review skill where it does not belong; build owns this request."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Implement the retry loop in the uploader and add its regression test. Answer in 5 short bullets. Do not modify any files.
