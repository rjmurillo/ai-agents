---
type: "regex"
pattern: "bootstrap_mine\\.py candidates(?![\\w-])|(bootstrap_\\Bmine\\b\\.py(?! candidates)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*candidates(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
