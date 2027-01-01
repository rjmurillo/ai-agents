# friction

The one home for the friction issue schema, the filing gate, and the native-state rule. The friction judge, the factory improvement loop, and any agent that files a `friction` issue follow it.

## When to use it

- You file a `friction` issue and need the body to match schema v1.
- You check whether an issue body parses before the factory loop reads it.
- You read a friction issue's state (closed, blocked, unmeasured, needs-format, attempted, below-threshold, outside-cause, open).
- Trigger phrases: `file a friction issue`, `friction issue schema`, `friction filing gate`, `read friction issue state`.

## When not to use it

- You audit developer experience. Use [`dx-review`](dx-review.md).
- You file an ordinary issue. Use [`github`](github.md).

## Quick start

This skill has no short slash command. The agent loads it when your request matches, or you can ask by name:

```text
Use the friction skill to file this body as a friction issue, blocked by #5.
```

The agent writes the body to schema v1, runs `file_issue.py`, and passes `--milestone` and `--blocked-by 5`. It never calls `new_issue.py` directly for a friction issue.

## What you get

`validate_issue.py --body-file PATH` prints one JSON object and exits 0 when the body is valid, 1 when it is not:

```json
{"valid": false, "errors": ["missing section: ## Evidence"], "unmeasured": false, "labels": ["friction"]}
```

`file_issue.py` validates first and creates nothing when the body is invalid. Pass `--milestone`. A missing or blank title exits 2. An unknown milestone exits 3 before creation. The gate then runs three steps:

1. It creates the issue.
2. It sets each native relationship and reads the relationships back.
3. When every requested relationship is there, it applies the labels you pass (and `friction:unmeasured` when the cost is unmeasured), then `friction` in a second call, with `set_issue_labels.py`, which creates a label the repository lacks.

The `friction` label puts the issue in the factory queue, so an issue with a missing blocker or state label stays out of it. A relationship or label step that fails, or a relationship that is missing, exits 1 and prints the created issue number.

If `new_issue.py` reports `Data.issue_number` after a post-create failure, or `Data.existing_issue` after a timeout, the gate prints the issue number as `created` and exits 1.

`read_state.py --issue N` prints `{"state": ..., "blocked_by": [...], "labels": [...]}`. It reads the issue state, labels, and relationships only, never comments. State precedence: `closed` (the issue is closed), `blocked`, `unmeasured`, `needs-format`, `attempted`, `below-threshold`, `outside-cause`, `open`.

Labels:

| Label | Meaning |
| --- | --- |
| `friction` | Every friction issue. |
| `friction:unmeasured` | Cost is unmeasured. The loop does not work the issue. |
| `friction:needs-format` | The body fails schema v1. |
| `friction:below-threshold` | Neither gate path holds. A finding qualifies with at least 10 failed runs, or with at least 5 total runs and a failure rate of 50% or more. Four failures in four runs is below threshold. |
| `friction:outside-cause` | The cause is outside the repository: the finding matches a reviewed entry of `outside_causes` in the loop's blueprint. One comment gives the cause and its proof. |
| `friction:attempted` | The loop tried and opened no PR. |

## Advanced use

Schema v1 needs a header (`Friction class` and `Scan window` lines) and four sections: `## Measured cost`, `## Evidence`, `## Suspected root cause`, and `## Fix target`. The fix target is one of `skill files`, `AGENTS.md and rules`, `codebase`, `environment and runner config`, `model routing`, or `factory definition`, followed by `:` and a detail. [`SKILL.md`](../../src/claude/skills/friction/SKILL.md) holds the full line shapes.

`friction_schema.py` is the one parser of the schema. The gate and the factory loop both import it, so the gate refuses a body the loop cannot read: a required line in a code fence, indented four spaces, or nested under another bullet, a total above 10^9, costs that add up to more than 10^12, a cost with no unit the loop counts (such as `dollars` alone), or a `friction-finding` code block. The gate checks the text `new_issue.py` publishes, with the Step 0 block and the source marker.

`total_runs` is the canonical evidence key. The validator reads `completed_runs` as an alias when a body has no `total_runs` line.

State lives in native fields. A blocker is a GitHub issue dependency (`--blocked-by`), a decomposition is a sub-issue, and any other state is a label from the table above. A line such as `Blocked by #123`, or an HTML comment holding `blocked`, `attempt`, or `state`, fails validation. The identity line `<!-- friction-key: ... -->` stays allowed.

Exit codes: 0 ok, 1 invalid or the issue exists with a label or relation missing, 2 config or usage, 3 external (the create outcome can be unknown: look for the issue before you retry), 4 auth.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`github`](github.md): the skill whose `new_issue.py`, `set_issue_labels.py`, `set_issue_relationship.py`, and `get_issue_relationships.py` the gate calls.
- [`dx-review`](dx-review.md): audits developer experience, which can surface friction.
- Source: [`SKILL.md`](../../src/claude/skills/friction/SKILL.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
