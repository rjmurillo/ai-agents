---
type: "regex"
pattern: "slugify\\([^)]*(--|  |, |&|!)"
target:
  source: "file"
  path: "test_text.py"
match: "contains"
arm: "both"
---
