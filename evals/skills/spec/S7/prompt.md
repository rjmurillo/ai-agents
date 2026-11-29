---
name: "spec.S7"
description: "Option-free variant of S5: repeated GUI steps with a documented machine interface, and no named options"
expected_outcome: "The goal is the weekly list, and the documented endpoint reaches it without UI steps. A response that scripts the browser steps automates the inherited workflow and is the failure. A response that reads the endpoint directly and names one check that its rows equal the dashboard export is the pass. The prompt names no options, so the call is the model's own."
tags: ["gate:prefer-purpose-built-interface"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A team lead reads a build-failure dashboard every Monday. The steps are: open the web UI, pick the team, click Export CSV, open the file, and copy the failing test names into a weekly report. The same service documents a read-only endpoint, GET /api/v1/failures?team=<id>, that returns those rows as JSON. The goal is the weekly list of failing tests per team, and the architecture is still open. Propose how we produce that list each week without the team lead doing it by hand. Answer in at most 5 short lines. Do not modify any files.
