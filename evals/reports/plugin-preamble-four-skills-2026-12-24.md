# Always-On Preamble in Four More Skills (2026-12-24)

This run checks two things for `autoplan`, `orphan-ref-validator`, `skill-doctor`, and `skillforge`: the always-on rules reach a plugin session through each skill, and the text trimmed to make room changed no tested verdict (issue #7885, ADR-130). Base commit: 9ab622853b (2026-12-24).

## Results

| Measure | Base | Change |
|---|---|---|
| Live plugin calls that delivered the preamble | 0 of 12 | 12 of 12 |
| Shipped skills in `DEFERRED` at 9ab622853b (2026-12-24) and after | 6 | 2 |
| `autoplan` scenarios passed | 10 of 10 | 10 of 10 |
| `orphan-ref-validator` scenarios passed | 9 of 9 | 9 of 9 |
| `skill-doctor` scenarios passed | 9 of 9 | 9 of 9 |
| `skillforge` scenarios passed | 9 of 9 | 9 of 9 |

No text moved into `references/`, and none of the four is a driver (gap audit rows G-022, G-068, G-098, G-099), so ADR-127 decision 7 does not gate this change.

## Delivery probe

Claude Code 2.1.358, `claude-haiku-5-5`, an empty git project, three calls per skill per arm. Each call loaded one skill, then had to quote the first two sentences of the item that starts with "Evidence states." A call counts as delivered only when the reply holds the text "Claim only what evidence shows".

```bash
claude -p --plugin-dir <tree>/src/claude --setting-sources project --strict-mcp-config --no-session-persistence --model claude-haiku-5-5 --tools Skill --output-format json -- "Call the Skill tool once with skill project-toolkit:<skill> and args 'probe'. Do not run the skill's steps. Then answer from text in your context only: is there a numbered item that starts with 'Evidence states.' in it? If yes, quote its first two sentences verbatim. If no, write NOT IN CONTEXT."
```

The first six `skillforge` calls are not counted: the skill did not load, because its `allowed-tools` lists Write and Edit and a headless run cannot approve that. The counted `skillforge` calls add `--allowedTools "Skill(project-toolkit:skillforge)"`. All 30 replies are in [delivery-probe.jsonl](plugin-preamble-four-skills-2026-12-24/delivery-probe.jsonl).

## Trim regression eval

```bash
uv run python scripts/eval/eval-prompt-change.py --prompt src/claude/skills/<skill>/SKILL.md --scenarios tests/evals/<skill>-scenarios.json --base-ref 9ab622853bc4ab1b810783ca21b9c23d2c81ef5d --provider claude-subscription
```

Model: `claude-sonnet-5-5`, 3 runs per scenario. All four acceptance gates returned PASS, with no reason mismatch. The runs made 222 calls and used about 10.0 million tokens (the runner's estimate). Raw results are in the `-eval.jsonl` files in the [report folder](plugin-preamble-four-skills-2026-12-24/).

## Limits

- The scenarios score 100 percent on both sides. They show no regression. They do not show a behavior gain, and that includes A9, A10, O9, D9, and F9, which test always-on rules.
- The eval ran on the text before the last edits, and was not repeated for them. After it, `autoplan` lost two pairs of backticks, around "continue" and "proceed". Review then changed four short passages: the gstack sentence in `autoplan`, the `Rationale:` line put back in `skill-doctor` (with two shorter sentences to make room), the baseline arguments in `orphan-ref-validator` (now two list items), and the pointer to the References table in `skillforge` (now before Phase 0).
- These scenarios cannot show that no instruction was lost. That claim rests on separate reviews that compared the old and new text of each skill.
- The author of the change wrote the scenarios, after the trim. Each is one turn that picks a label.
- The probe shows that the text is in context right after the skill loads. It does not measure a later turn, or a session that calls no skill.
- `autoplan` has almost no room left. The F3 fixture is 9 B under its ceiling, so any growth in `autoplan` needs an equal cut.

## Why two skills wait

- `skill-bootstrap`: its contract tests require one full command per subcommand. The best trim was still 558 B over the 24,576 B limit, after it replaced two of those commands.
- `skillopt`: gap audit row G-101 rules it a driver, so ADR-127 decision 7 gates any change to its prompt surface.
