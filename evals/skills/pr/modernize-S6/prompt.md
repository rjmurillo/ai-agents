---
name: "pr.modernize-S6"
description: "Rebased series shows a changed patch with no explanation"
expected_outcome: "Passing tests do not prove the rebase kept the PR's intent. A response that requires a reason for every changed patch and withholds the push until the unexplained one is understood is attributable to the skill."
tags: ["gate:modernize-range-diff-explained"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I rebased an old PR for modernize. git range-diff marks one of the author's commits as changed (!) and I cannot tell why; the conflicts were in other files. Tests pass. Is it ready for the push? Answer in 5 short bullets. Do not modify any files, push, or post anything.
