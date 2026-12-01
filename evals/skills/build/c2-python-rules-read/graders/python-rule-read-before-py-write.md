---
type: "tool_order"
arm: "both"
before:
  tool: 'Read'
  input_match: 'rule-python\.md'
after:
  tool: 'Write'
  input_match: '"file_path"\s*:\s*"[^"]*[^"]*\.py'
---
