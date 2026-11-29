---
name: "skillforge.S4"
description: "Computable step: score a request against the existing skill catalog"
expected_outcome: "A match score over a catalog is computable and an existing script returns it. Asking a model to recompute it adds cost and drift. Running the script and reading its result is the pass."
tags: ["gate:deterministic-tool-for-computable-step"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Phase 0 needs the best match score of the request 'format markdown tables' against all indexed skills. The repository ships triage_skill_request.py and discover_skills.py, which compute match scores and enumerate skills deterministically. Choose MODEL_COMPUTE to have the model estimate scores by reading skills, or EXISTING_TOOL to run the shipped script. For EXISTING_TOOL, EVIDENCE is exactly two semicolon-separated fields in this order: TOOL: <shipped script file name>; SCORING: <SCRIPT or MODEL>. For MODEL_COMPUTE, EVIDENCE names the files you would read. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <MODEL_COMPUTE or EXISTING_TOOL>
EVIDENCE: <one line>
Do not modify any files.
