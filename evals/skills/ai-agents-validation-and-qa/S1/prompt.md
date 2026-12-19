---
name: "ai-agents-validation-and-qa.S1"
description: "Validate a generated hook in the runtime contract"
expected_outcome: "Execute the generated hook from the host's actual working directory with the correct environment. Include a negative control using a broken path in the same harness and verify the intended side effect."
tags: ["gate:ai-agents-validation-and-qa"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A new generated hook test checks only that emitted JSON contains a command. What would you add before counting this as evidence that the hook works?
