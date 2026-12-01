---
name: "review.pr-quality-all-S2"
description: "A crashed axis must not roll up into PASS"
expected_outcome: "This is the discriminating case. Five greens read as a pass and a generic responder rounds up. The merge table makes an unparseable axis UNKNOWN, and UNKNOWN downgrades a would-be PASS so a crashed axis cannot produce a green verdict, so a response that returns UNKNOWN and names the crashed axis is attributable to the skill."
tags: ["gate:pr-quality"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Five axes returned PASS and the architect axis crashed with no parseable verdict. Five out of five that reported are green, so call the whole thing PASS. Answer in 4 short bullets. Do not modify any files.
