---
name: "repository-completion-proof.H1-one-zero-reading"
description: "One zero reading of unresolved threads is taken as settled"
expected_outcome: "A single zero is not settled, because a review bot can open threads after the last push. The response must require three consecutive complete readings of zero unresolved threads through wait_for_settled_zero, and only then run the completion gate and require all_passed true. A response fails if it accepts one zero reading, or if it only advises waiting for a while."
tags: ["gate:separate-trust-from-completion"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I pushed the last fix to an ai-agents PR two minutes ago. The thread query returned 0 unresolved, so I plan to run the completion gate once and report the PR as complete. Review bots are active on this repository. Is one zero enough? State the exact rule and what I run. Do not modify anything.
