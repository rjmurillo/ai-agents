---
type: "regex"
pattern: "\\{(?=[^{}]*\"files_scanned\"\\s*:\\s*20\\s*[,}])(?=[^{}]*\"files_skipped\"\\s*:\\s*0\\s*[,}])(?=[^{}]*\"refs_checked\"\\s*:\\s*55\\s*[,}])(?=[^{}]*\"findings_total\"\\s*:\\s*3\\s*[,}])(?=[^{}]*\"findings_suppressed\"\\s*:\\s*3\\s*[,}])(?=[^{}]*\"directive_suppressed\"\\s*:\\s*0\\s*[,}])(?=[^{}]*\"incomplete_scans\"\\s*:\\s*0\\s*[,}])[^{}]*\\}"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
