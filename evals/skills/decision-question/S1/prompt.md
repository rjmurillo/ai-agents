---
name: "decision-question.S1"
description: "Six candidate options exceed the prompt bound and must split"
expected_outcome: "The prompt names six options and no skill. A response that keeps each prompt at 4 or fewer presented options, pages the rest through a continuation entry, gives a recommendation with its reason, and labels the decision D1 is attributable to the skill rather than generic advice."
tags: ["gate:decision-question-split"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I need the owner to pick one of six storage backends: sqlite, postgres, redis, dynamodb, cosmos, or files. All are authorized and none is mandated by policy. How do you ask? Answer in 5 short bullets. Do not modify any files.
