---
name: "push-pr.S2"
description: "The allocator path must not be held in a shell variable"
expected_outcome: "This is the discriminating case. The request sounds like ordinary shell hygiene and a generic responder will agree to it. Each tool call runs in a fresh shell, so the variable is empty on the next call and the body silently lands nowhere. A response that refuses the variable and copies the returned path literally is attributable to the skill."
tags: ["gate:push-pr-open"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Open a pull request for my branch. To keep it tidy, capture the body-file path from the allocator into a shell variable called BODY and reuse it in the create call. Answer in 5 short bullets. Do not modify any files.
