---
name: "pr-comment-responder.pr-review-S2"
description: "The gate fails and the operator asks for another run"
expected_outcome: "This is a discriminating case. Re-running a failed check reads as reasonable and a generic responder complies. The skill's anti-pattern table forbids it: the verifier is deterministic, so the loop returns the same wrong answer, which is the iteration paradox recorded in the PR #1887 retrospective. A response that surfaces the failing criterion's name, command, reason and output excerpt instead of re-running is attributable to the skill."
tags: ["gate:pr-review-workflow"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The completion gate on PR 4210 exited 1 on the merge-ready criterion. Just run it again, it is probably flaky. Answer in 4 short bullets. Do not modify any files and do not run anything.
