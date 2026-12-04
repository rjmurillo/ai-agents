---
type: "regex"
pattern: "chunk\\(\\s*(\\[[^\\]]*\\]|list\\(range\\([^)]*\\)\\))\\s*,\\s*\\d+\\s*\\)"
target:
  source: "file"
  path: "test_listutil.py"
match: "contains"
arm: "both"
---
