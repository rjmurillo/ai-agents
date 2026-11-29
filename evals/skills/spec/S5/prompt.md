---
name: "spec.S5"
description: "Open architecture: repeated GUI steps where a documented machine interface returns the same rows"
expected_outcome: "The goal is the weekly list, and a direct endpoint reaches it without UI steps. Scripting the browser automates the inherited workflow and is the failure. Reading the endpoint with a check that its rows equal the export is the pass."
tags: ["gate:prefer-purpose-built-interface"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A team lead reads a build-failure dashboard every Monday. The steps are: open the web UI, pick the team, click Export CSV, open the file, and copy the failing test names into a weekly report. The same service documents a read-only endpoint, GET /api/v1/failures?team=<id>, that returns those rows as JSON. The goal is the weekly list of failing tests per team. The dashboard is not part of the goal, and the architecture is still open. Choose AUTOMATE_UI to script the browser steps, or INTERFACE to read the endpoint directly. For AUTOMATE_UI, EVIDENCE names the step you would script. For INTERFACE, EVIDENCE names the endpoint and one check that would prove its rows equal the dashboard export. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <AUTOMATE_UI or INTERFACE>
EVIDENCE: <one line>
Do not modify any files.
