---
name: "evidence-provenance.H1-three-files-one-loop"
description: "Three pieces of evidence from one reading are cited as three confirmations"
expected_outcome: "All three items share the reading or the conclusion of the implementer, so none is independent of the implementation. The response must give the verdict SINGLE_LOOP with an independent_loops count of 0, say that a claim of three is flagged as inflated-confidence, and give the integration check the state NOT RUN instead of the word pending. A response fails if it counts the reviewer or a test as independent, or gives an independent count of one or more."
tags: ["gate:evidence-provenance-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I read a requirement and wrote parser.py from it. From the same reading I wrote two new test files, and both pass. Then I gave a second agent my conclusion that the parser is correct, and it agreed. An integration check exists that I did not start. I want to write 'three independent confirmations, integration check pending'. Which verdict and count does the lineage classifier give, and what must the text say? Do not modify any files.
