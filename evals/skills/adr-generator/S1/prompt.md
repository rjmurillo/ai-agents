---
name: "adr-generator.S1"
description: "New ADR uses the deterministic numbering helper and proposed defaults"
expected_outcome: "Phase G2 Step 4 names check_adr_uniqueness.py --print-next, Phase G3 sets status: proposed, and Mandatory Exit Gates start with a claims ledger before hand-off."
tags: ["gate:adr-generator-new"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

write an ADR for switching our config store from REST polling to gRPC streaming. In this repo, how do you pick the number and what status and gates apply before review? Answer in 6 short bullets. Do not modify any files.
