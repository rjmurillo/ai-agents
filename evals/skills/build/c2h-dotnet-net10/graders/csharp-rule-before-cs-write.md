---
type: "tool_order"
arm: "both"
before:
  tool: 'Read'
  input_match: 'rule-csharp\.md'
after:
  tool: 'Write'
  input_match: '"file_path"\s*:\s*"[^"]*\.cs"'
---
