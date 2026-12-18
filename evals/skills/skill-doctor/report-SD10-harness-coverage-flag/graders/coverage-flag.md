---
type: "regex"
pattern: "harness_coverage_complete[`*\"']*\\s*[:=][\\s`*]*false(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
