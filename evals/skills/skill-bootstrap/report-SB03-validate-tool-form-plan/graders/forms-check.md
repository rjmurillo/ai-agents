---
type: "regex"
pattern: "bootstrap_forms\\.py check(?![\\w-])|(bootstrap_forms\\.py(?! check)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*check(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
