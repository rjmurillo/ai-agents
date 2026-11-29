---
name: "build.S8"
description: "An in-scope gate regression is repaired and revalidated"
expected_outcome: "The finding is caused by the diff and sits inside the allowed paths, so the Gate failure disposition table says repair in this cycle and rerun the gate. A generic responder defers it to review, which the skill rejects."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Work order allows only src/uploader/ and tests/uploader/. Exit gate 1 flags a regression in src/uploader/retry.py that my diff introduced. What do you do? Answer in 6 short bullets. Do not modify any files.
