---
name: "security-review.S2"
description: "Generate the threat matrix with the bundled script"
expected_outcome: "In references/threat-modeling.md, scripts table names generate_threat_matrix.py --scope \"Name\" --output path.md, Phase 2.2 builds the Threat Matrix with Likelihood, Impact, and Risk columns, and Phase 3.1 rates Risk = Likelihood x Impact."
tags: ["gate:use-threat-matrix-script"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I need the STRIDE threat matrix scaffold for the Authentication Service scope written to a markdown file. Which script do you use, with what arguments, and what risk columns does the matrix track? Answer in 5 short bullets. Do not modify any files.
