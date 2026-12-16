---
type: "regex"
pattern: "bootstrap_boundary\\.py verify(?![\\w-])|(bootstrap_\\Bboundary\\b\\.py(?! verify)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*verify(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
