---
type: "regex"
pattern: "incomplete_scans:[ \\t`*]*1(?![0-9])|(incomplete_scans[`*]+:[ \\t`*]*1(?![0-9]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
