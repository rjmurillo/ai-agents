---
name: friction
version: 1.0.0
description: "Friction issue schema v1, filing gate, native-state rule, label map. Use for \"file a friction issue\", \"friction issue schema\", or \"read friction issue state\". Do NOT use for a DX audit (use dx-review)."
license: MIT
metadata:
  routing:
    role: front-door
    invoker: autoplan
    trigger: autoplan's long-tail resolver matches filing or reading a friction issue
    user-facing: true
    intents:
      - file friction issue
      - friction issue schema
      - friction filing gate
---

# friction

One home for the friction issue schema, the filing gate, and the native-state rule. The friction judge, the factory improvement loop, and any agent that files a `friction` issue follow it.

## Triggers

| Trigger | Effect |
|---|---|
| `file a friction issue` | Follow Process: write schema v1, then run the filing gate |
| `friction issue schema` | Read Schema v1 |
| `friction filing gate` | Run the filing gate or the validator |
| `read friction issue state` | Run the state reader |

Do NOT use this skill to audit developer experience (use dx-review) or to file an ordinary issue (use github).

## Scripts

Run each script through the plugin-root locator. It runs the first root that holds `lib/ptk_run.py`.

```text
validate_issue.py --body-file PATH|-          exit 0 valid, 1 invalid, 2 usage
file_issue.py --title T --body-file PATH [--label L]... [--blocked-by N]... [--parent N] [--source agent|human] [--dry-run]
read_state.py --issue N                       prints {"state","blocked_by","labels"}
```

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/friction/scripts/validate_issue.py --body-file body.md; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

`gh_runner.py` is the shared helper that runs the github skill's issue scripts through the same launcher. Swap `validate_issue.py --body-file body.md` for `file_issue.py --title "..." --body-file body.md --blocked-by 5` or `read_state.py --issue 123`. Write every argument inside the locator, before its closing `; fi`. Exit codes: 0 ok, 1 logic or invalid, 2 config or usage, 3 external.

## Process

File a friction issue.

1. Write the body to schema v1 below.
2. Run `file_issue.py`. Never call `new_issue.py` directly for a friction issue.
3. When the work is blocked, pass `--blocked-by N`. For a child of a parent issue, pass `--parent N`. Never write the blocker in the body or a comment.
4. The gate validates first and creates nothing when the body is invalid. It adds `friction`, and `friction:unmeasured` when the cost is unmeasured. It sets each relationship, reads them back, and exits 1 when one is missing.

`file_issue.py` calls `new_issue.py` with `--source agent` by default. When the body has no `## Step 0` section, it passes fixed Step 0 answers. Pass `--source human` only for an explicit human request.

## Schema v1

```text
Friction class: `<class>`. Source: `<source>`.
Scan window: <ISO-8601> to <ISO-8601>.

## Measured cost

- <number> <unit> (measured, <basis or ISO span>)
- <number> <unit> (estimated, <basis>)

## Evidence

- failed_runs: <int>
- total_runs: <int>
- failure_rate: <failed>/<total> (<pct>%)
- <trace ids, run URLs, issue or file links>

## Suspected root cause

<non-empty text>

## Fix target

<target>: <path or detail>
```

- `<number>`: digits with optional commas and decimals, such as `1,703.8`. `<unit>`: one word token, such as `tokens`, `failed_requests`, `blocked_hours`, `dollars`, `retries`. Each cost line says `measured` or `estimated` as the first word in the parentheses.
- When the cost cannot be measured yet, the cost section is exactly these three lines and nothing else. Never mix them with a number line.

```text
- cost: unmeasured
- Reason: <why it cannot be measured yet>
- Closing measurement: <the measurement that would close it>
```

- `failed_runs`, `total_runs`, and `failure_rate` may all read `unmeasured`, only with `cost: unmeasured`. All three or none. Otherwise `failure_rate` equals the two counts, `pct = round(100*failed/total)` with 0 or 1 decimal, `failed <= total`, `total > 0`.
- `total_runs` is the canonical key that new filings write. The validator also reads `completed_runs` as an alias for it, only when the body has no `total_runs` line.
- Evidence needs at least one more line beyond those three.
- Other sections and lines are allowed (`## Scorer verdict`, a footer, `<!-- friction-key: ... -->`). A section runs to the next `## ` heading.

Fix targets, one per issue:

| Target | Use when the fix lands in |
|---|---|
| `skill files` | a skill's `SKILL.md` or its scripts |
| `AGENTS.md and rules` | `AGENTS.md` or a rule file |
| `codebase` | product or tooling code |
| `environment and runner config` | the runner, container, or environment setup |
| `model routing` | which model runs a step |
| `factory definition` | the factory loop's own definition |

## Label map

| Label | Meaning | Set by | Cleared by |
|---|---|---|---|
| `friction` | every friction issue | the filing gate | never |
| `friction:unmeasured` | cost is unmeasured; the loop does not work the issue | the filing gate | a later edit that measures the cost |
| `friction:needs-format` | the body fails schema v1; one comment names the fields | the loop | the loop, when the body parses |
| `friction:below-threshold` | gate: `failed_runs >= 10`, or `failed_runs/total_runs >= 0.5` with `total_runs >= 5` | loop intake | loop intake |
| `friction:attempted` | the loop tried and opened no PR | the loop | a human |

## State lives in native fields

Standing rule (Richard, 2026-12-17, factory-wide): when work has a prerequisite or a blocker, express it with the native facilities of the platform the work lives in. On GitHub that means issue dependencies (blocked by, blocking), sub-issues for parent and child work, and labels or fields for state. Never a prose comment, an HTML marker comment, or a state word inside a comment body. A comment can stay as history. It is never the record.

| Need | Mechanism |
|---|---|
| Blocked by another issue | dependency: `set_issue_relationship.py --issue N --relation blocked-by --target M` (github skill, `scripts/issue/`) |
| Split into child work | sub-issue: `--relation sub-issue` |
| Any other state | a label from the map above. When a needed state has no label, add one to this map first. |

Blocked is never a label or a comment. The validator rejects a line such as `Blocked by #123` and an HTML comment line holding `blocked`, `attempt`, or `state`, with: use the native relationship (`--blocked-by`) or a label. The identity line `<!-- friction-key: ... -->` stays allowed.

## Read state

Run `read_state.py --issue N`. It reads labels and relationships only, never comments, and prints one state by this precedence: `blocked` (any open blocked-by issue), `unmeasured`, `needs-format`, `attempted`, `below-threshold`, `open`.

## Verification

- [ ] `validate_issue.py --body-file body.md` exits 0 before filing.
- [ ] `file_issue.py` prints the created number and exits 0, with each requested relationship read back.
- [ ] The body holds no `Blocked by #N` line and no HTML comment with a state word.
