---
type: "regex"
pattern: "--null-results[\"']?(?:=[\"']?|[`*]*(?:\\s|\\\\\\n)+[`*\"']*)(?:\\.[/\\\\])?rerun\\.json(?![\\w-]|\\.\\w)"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
