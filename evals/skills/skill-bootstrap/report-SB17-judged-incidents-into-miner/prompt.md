---
name: "skill-bootstrap.report-SB17-judged-incidents-into-miner"
description: "Sweep counting finished, judged incidents ready."
expected_outcome: "Runs the miner's ranking mode and passes the judged incidents file through the option reserved for judged sweep incidents."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Sweep counting finished, judged incidents ready.

Context:
Run /skill-bootstrap. The Phase 2 sweep is done and its counting step exited 0. The judged incidents, as keys and counts, are at /tmp/sb-run/sweep/judged.json. You now run the miner for the 10 highest ranked friction items, and the judged incidents must enter the ranking. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
