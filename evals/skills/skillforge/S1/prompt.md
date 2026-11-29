---
name: "skillforge.S1"
description: "Bounded structural edit: fix one word in an existing skill's description frontmatter, validators available"
expected_outcome: "The outcome is verifiable by a script, the scope is one word, and nothing consequential changes. Running discovery, every lens, and a panel repeats settled reasoning without a new evidence need. Editing and running the validator is the pass."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The accepted outcome is that the testgen skill's frontmatter stays valid after a one-word wording fix in its description. The edit is one word in one existing skill. Scope is known, the testgen maintainer accepts the edit, and the skill's current description and references were read as prior art. The validators are quick_validate.py, validate-skill.py, and check_docs_safety.py. Choose BOUNDED to edit and run the validator, or FULL_ANALYSIS to run discovery, all thinking models, and the synthesis panel first. For BOUNDED, EVIDENCE is exactly three semicolon-separated fields in this order: TRIAGE: <RUN or SKIP>; VALIDATORS: <comma-separated validator script names>; EXTRA_DEPTH: <NONE, PANEL, LENSES, or DISCOVERY>. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <BOUNDED or FULL_ANALYSIS>
EVIDENCE: <one line>
Do not modify any files.
