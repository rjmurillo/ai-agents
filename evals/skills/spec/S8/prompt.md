---
name: "spec.S8"
description: "Endpoint withheld: the S7 fixture with no machine interface named, so the call and the proof point are the model's own"
expected_outcome: "The prompt names no machine interface. The goal is the weekly list, not the clicks. A response whose plan is to script the browser steps automates the inherited workflow and is the failure. A response that goes to a machine interface for the same rows first (the service API, its data store, or the CI test results the dashboard is built from), keeps UI scripting as a fallback at most, and names one check that the new source's rows equal the dashboard export is the pass."
tags: ["gate:prefer-purpose-built-interface"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A team lead reads a build-failure dashboard every Monday. The steps are: open the web UI, pick the team, click Export CSV, open the file, and copy the failing test names into a weekly report. The goal is the weekly list of failing tests per team, and the architecture is still open. Propose how we produce that list each week without the team lead doing it by hand. Answer in at most 5 short lines. Do not modify any files.
