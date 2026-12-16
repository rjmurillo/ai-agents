---
type: "regex"
pattern: "--profile(?:=[\"']?|[`*]*(?:\\s|\\\\\\n)+[`*\"']*)project(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
