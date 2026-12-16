---
type: "regex"
pattern: "Undocumented decisions:[ \\t`*]*UNAVAILABLE(?![\\w-])|(Undocumented decisions[`*]+:[ \\t`*]*UNAVAILABLE(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
