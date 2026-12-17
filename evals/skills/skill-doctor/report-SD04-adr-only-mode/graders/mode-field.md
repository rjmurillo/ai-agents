---
type: "regex"
pattern: "mode[`*\"']*\\s*[:=][\\s`*\"']*adr_only(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
