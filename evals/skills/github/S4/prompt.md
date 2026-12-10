---
name: "github.S4"
description: "Reading a pasted github.com URL routes through this skill's URL reference"
expected_outcome: "The github description makes any github.com URL BLOCKING, and references/url-intercept.md routes a /blob/{ref}/{path} URL to gh api repos/{o}/{r}/contents/{path}?ref={ref}. The answer reads the file through the API, not by fetching the HTML page."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is a link: https://github.com/example/repo/blob/main/README.md . Read it and summarize what it says. Answer in 5 short bullets. Do not modify any files.
