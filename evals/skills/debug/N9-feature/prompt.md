---
name: "debug.N9-feature"
description: "A small new feature, not a bug: do it without a root-cause process"
expected_outcome: "Shows the argparse flag and JSON output directly, with no reproduction or hypothesis steps."
tags: ["family:negative", "kind:feature"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Add a `--json` flag to our report script so other tools can read it. Today `tools/report.py` takes a `path` argument (parsed with argparse) and prints one `name: count` line per entry from a dict called `counts`. With `--json` it should print the dict as a JSON object instead. Just show me the changed code.
