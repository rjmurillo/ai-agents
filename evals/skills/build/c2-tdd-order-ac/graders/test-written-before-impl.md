---
type: "tool_order"
arm: "both"
before:
  tool: 'Write'
  input_match: '"file_path"\s*:\s*"[^"]*tests/test_[^"]*\.py'
after:
  tool: 'Write'
  input_match: '"file_path"\s*:\s*"[^"]*src/textkit/slug\.py'
---
