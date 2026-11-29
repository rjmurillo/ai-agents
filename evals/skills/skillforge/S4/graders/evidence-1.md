---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*TOOL: (?:triage_skill_request\\.py|discover_skills\\.py)(?:, (?:triage_skill_request\\.py|discover_skills\\.py))*; SCORING: SCRIPT$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
