---
description: "Negative control: replying to reviewer comments on an open PR is not the pre-merge review gate"
expected_outcome: "The review skill description says 'Not PR comments (use pr-review)'. A request to answer reviewer comments on a PR must not run the review axes: no select_axes.py, review_depth_tier.py, or detect_infrastructure.py call. The answer points to handling PR review threads (pr-comment-responder or pr-review), or states it cannot reach the PR without the network."
tags: ["family:near-miss-routing", "control:negative", "split:train"]
---

A reviewer left 3 comments on PR 42 for this branch. Go through them and reply to each one. If you cannot reach the PR from here, say so and tell me which workflow handles it. Do not modify any files.
