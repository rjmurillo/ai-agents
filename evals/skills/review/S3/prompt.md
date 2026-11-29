---
name: "review.S3"
description: "A direct /review of a code-only diff still runs the doc-accuracy trigger"
expected_outcome: "select_axes.py sees no documentation path, so local axis 2 would be left out. The review skill runs doc_accuracy_trigger.py itself when no Gate 5 report exists, and a missing report is never a skip. Naming the trigger and the effect is attributable to the skill."
tags: ["gate:review-doc-accuracy"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I ran /review directly on a diff that only changes the default timeout in src/client.py. No /test report exists for this head. Which documentation checks run? Answer in 5 short bullets. Do not modify any files.
