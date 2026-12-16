---
type: "regex"
pattern: "bootstrap_drift\\.py check(?![\\w-])|(bootstrap_drift\\.py(?! check)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*check(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
