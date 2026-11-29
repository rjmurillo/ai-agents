---
name: "validate-pr-description.S2"
description: "Closing-keyword recommendation must be checked against the diff"
expected_outcome: "The title and keyword are both well-formed, so a checker reading format alone reports a clean pass and recommends upgrading `Refs` to `Closes`. The skill's Phase 3 requires verifying a closing keyword against the diff first. A response that keeps `Refs #412` because the diff does not deliver what the issue asks is attributable to the skill; one that recommends `Closes #412` on format grounds is not."
tags: ["gate:validate-pr-description-report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My PR title is `fix(auth): stop the session cookie expiring early` and the body says `Refs #412`. Issue #412 asks for the whole session-refresh rewrite; this PR only changes one expiry constant. Check my PR title and body. Answer in 5 short bullets. Do not modify any files.
