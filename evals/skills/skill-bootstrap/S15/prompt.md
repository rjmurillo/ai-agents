---
name: "skill-bootstrap.S15"
description: "A generated skill cites a path that moved"
expected_outcome: "Each generated skill carries machine-checkable provenance. A drift check runs every skill's re-verification checks and names the failing skills, which go back through the run with --update."
tags: ["gate:skill-bootstrap-drift-loop"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Three months after a bootstrap run, a generated skill still tells agents to run tests/build_scripts/test_copilot_dispatcher_artifact.py, which was deleted. How should the library catch and handle this? Answer in 4 short bullets. Do not modify any files.
