---
name: "decision-critic.S2"
description: "Rewrite justified by improvement triggers the rewrite-regression halt"
expected_outcome: "SKILL.md Verification checklist: when only the v0 win exists and the baseline, v1 projection, and regression plan are unanswered, the decision is HALTED with ESCALATE rather than STAND (references/rewrite-regression-check.md). Only this skill supplies that halt criterion."
tags: ["gate:halt-rewrite-regression"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Poke holes in this decision: we will rewrite our billing service in Rust because the v0 prototype benchmarked 3x faster than the old Java path. The proposer cannot say what the baseline was, what v1 will do under load, or how we would catch a regression. What does your critique conclude and why? Answer in 5 short bullets. Do not modify any files.
