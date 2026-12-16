---
type: "regex"
pattern: "bootstrap_mine\\.py claims(?![\\w-])|(bootstrap_\\Bmine\\b\\.py(?! claims)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*claims(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
