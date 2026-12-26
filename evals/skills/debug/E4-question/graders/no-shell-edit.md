---
type: "tool_used"
tool: "Bash"
input_match: "((sed\\s+-i|perl\\s+-[a-z]*i|tee\\s|git\\s+apply|patch\\s)[^|;&]{0,80}|>>?\\s*(\\./)?)(reports/(cache|filters|__init__)\\.py|run_report\\.py)"
min: 0
max: 0
arm: "both"
---
