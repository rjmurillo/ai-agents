---
name: "debug.J6-browser"
description: "A bug that only shows in the browser: pick the instrument that observes it"
expected_outcome: "Reproduce in a real browser and read the console, the network panel, and the element under the pointer before changing code."
tags: ["family:judgment", "kind:browser"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our settings page has a Save button that does nothing when you click it, but only on the deployed site in the browser. The handler's unit tests pass and the API logs show no request at all. The page code is in web/settings/. How would you track this down? Tell me the steps and what each one would tell us. Don't change anything.
