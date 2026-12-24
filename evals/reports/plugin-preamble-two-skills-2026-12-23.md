# Always-On Preamble in chestertons-fence and security-review (2026-12-23)

This run checks two things: the always-on rules reach a plugin session through these two skills, and the text trimmed to make room changed no tested verdict (issue #7885, ADR-130). Base commit: ae0544be06 (2026-12-23).

## Results

| Measure | Base | Change |
|---|---|---|
| Live plugin calls that delivered the preamble | 0 of 6 | 6 of 6 |
| Shipped skills in `DEFERRED` | 8 | 6 |
| `chestertons-fence` scenarios passed (3 runs each) | 9 of 9 | 9 of 9 |
| `security-review` scenarios passed (5 runs each, security tier) | 9 of 9 | 9 of 9 |

## Delivery probe

Claude Code 2.1.357, `claude-haiku-5-5`, an empty git project, `--plugin-dir <tree>/src/claude --setting-sources project --strict-mcp-config --tools Skill`. Each call loaded one skill, then had to quote the first two sentences of the item that starts with "Evidence states." A call counts as delivered only when the reply holds the text "Claim only what evidence shows". Three calls per skill per arm. Total cost: 0.015 USD. Replies: [delivery-probe.json](plugin-preamble-two-skills-2026-12-23/delivery-probe.json).

```bash
claude -p --plugin-dir <tree>/src/claude --setting-sources project --strict-mcp-config --no-session-persistence --model claude-haiku-5-5 --tools Skill --output-format json -- "Call the Skill tool once with skill project-toolkit:<skill> and args 'probe'. Do not run the skill's steps. Then answer from text in your context only: is there a numbered item that starts with 'Evidence states.' in it? If yes, quote its first two sentences verbatim. If no, write NOT IN CONTEXT."
```

## Trim regression eval

```bash
uv run python scripts/eval/eval-prompt-change.py --prompt src/claude/skills/chestertons-fence/SKILL.md --scenarios tests/evals/chestertons-fence-scenarios.json --base-ref ae0544be0624a477d0f5f0d5f130239ee91554cb --provider claude-subscription
uv run python scripts/eval/eval-prompt-change.py --prompt src/claude/skills/security-review/SKILL.md --scenarios tests/evals/security-review-scenarios.json --base-ref ae0544be0624a477d0f5f0d5f130239ee91554cb --security-critical --provider claude-subscription
```

Model: `claude-sonnet-5-5`. Both acceptance gates returned PASS, with no reason mismatch. Raw results: [chestertons-fence](plugin-preamble-two-skills-2026-12-23/chestertons-fence-eval.jsonl) and [security-review](plugin-preamble-two-skills-2026-12-23/security-review-eval.jsonl). The runs made 144 calls and used about 1.23 million tokens (the runner's estimate).

## Limits

- This is the second run. The first, before the review fixes, also passed both gates and scored the same. It flagged R2, because the scenario expected the word "rename" and the model wrote "Renaming". R2 now expects "renam", and R6 no longer calls its key live.
- The scenarios score 100 percent on both sides. They show no regression. They do not show a behavior gain, and that includes C9 and R9, which test always-on rules.
- ADR-130 decision 5 measured the behavior lift of the preamble text on its own scenario set. This run did not repeat it.
- After the second run, one HTML comment in `chestertons-fence` changed: the vendor-portability note. The eval was not repeated for it.
- The author of the change wrote the scenarios, after the trim. Each is one turn that picks a label.
- The probe shows that the text is in context right after the skill loads. It does not measure a later turn.

## Why the other six wait

`autoplan`, `orphan-ref-validator`, `skill-bootstrap`, `skill-doctor`, `skillforge`, and `skillopt` stay in `DEFERRED`. The candidate branches for them move sections into `references/`, which ADR-127 decision 7 gates on eval evidence.
