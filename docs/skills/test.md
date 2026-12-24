# test

Proves a change works across six gates: functional, non-functional, security, DevOps, developer experience and documentation, and observability. Each gate runs its own agent and returns a verdict. You get one overall verdict at the end.

## When to use it

- You finished `/build` and want evidence the change works.
- You want to know if a diff is ready for review.
- You want to check code against `.editorconfig`, `StyleCop.json`, or `Directory.Build.props` (see [Check style compliance](#check-style-compliance)).
- A validator fails unexpectedly, or you plan to change a validator or its config (see [Validator authority](#validator-authority)).
- Trigger phrases: `prove this works`, `run the test gates`, `check style compliance`, `validation failed unexpectedly`, `is this ready for review`. The folded procedures below add `validate editorconfig rules`, `check naming conventions`, `should I change the validator`, and `is this validator authoritative`.

## When not to use it

- You want to write the implementation or its first tests: use [`build`](build.md).
- You want to run pre-flight checks and open a PR: use [`ship`](ship.md).
- You want a pre-merge review of the diff: use [`review`](review.md).
- You want taste invariants such as file size or structured logging: use [`review`](review.md#taste-lints).
- You want to know who owns a file before you edit it: use [`evidence-provenance`](evidence-provenance.md).

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:test the retry logic in the upload client
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/test the retry logic in the upload client`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /test skill to ...`.

With no argument, `test` tests the current branch diff against the base branch. The base is that of the branch's one open PR that is not from a fork, or `main`. The report names the base and the reason for a fallback. It first classifies the diff by file type. It runs only the gates that apply, so no agent runs on a dimension the diff cannot touch.

## What you get

Each gate prints a block like this:

```text
GATE: Security
VERDICT: PASS|WARN|CRITICAL_FAIL
FINDINGS:
- [SEVERITY] (file:line) description: recommendation
```

Every finding cites `file:line`. Security findings also cite a CWE number. At the end you get a table with one row per gate and one overall verdict.

| Gate | Agent or skill | Checks |
| --- | --- | --- |
| 1 Functional | [`qa`](../agents/qa.md), plus [`code-qualities-assessment`](code-qualities-assessment.md) | Unit, integration, and acceptance coverage, edge cases, error paths |
| 2 Non-functional | [`analyst`](../agents/analyst.md) | Performance, scalability, reliability, complexity, maintainability |
| 3 Security | [`security`](../agents/security.md), plus [`security-scan`](security-scan.md) | Injection, authentication, secrets, input validation, dependencies |
| 4 DevOps | [`devops`](../agents/devops.md) | Pipeline impact, Actions security, shell quality, reproducible builds, artifacts |
| 5 DX and docs | [`orphan-ref-validator`](orphan-ref-validator.md), [`dx-review`](dx-review.md), [`technical-writing`](technical-writing.md) | Broken references, developer experience, documentation accuracy |
| 6 Observability | [`architect`](../agents/architect.md) | Logging, metrics, alerting, tracing, health checks |

Gate 5 can also return `ERROR`. The overall verdict is `CRITICAL_FAIL` if any gate fails or reports `ERROR`. It is `WARN` if any gate warns. Otherwise it is `PASS`. The skill hands the gate verdicts to [`quality-grades`](quality-grades.md) for the overall score.

Hand-off (ADR-123): Writes `test-gate-report`. Next: [`review`](review.md). `metadata.inputs` and `metadata.outputs` in the skill's frontmatter declare the same data.

## Advanced use

### Which gates run

Step 0 classifies changed files and prints `PR TYPE: [type]. Running gates: [list].`

| Type | Patterns | Gates |
| --- | --- | --- |
| CODE | `*.py`, `*.ps1`, `*.ts`, `*.js`, `*.cs` | 1 to 6 |
| WORKFLOW | `*.yml` under `.github/workflows/` | 1, 3, 4, 5 |
| CONFIG | `*.json`, `*.yaml` outside workflows | 3, 4, 5 |
| DOCS | `*.md`, `*.txt`, `*.rst` | 5 only |
| MIXED | A combination | Per-file rules |

Gate 5 runs for every type. A plugin manifest is a CONFIG file and still a developer interface. The Gate 5 trigger decides whether `dx-review` runs, not the file extension.

### Behavior to know

- A `CRITICAL_FAIL` in one gate does not stop the others. Findings add up.
- Gates run once, at the final head. During edits, run focused checks only.
- When a test fails, the skill forms a hypothesis before it changes code.
- If the diff touches Claude Code or Copilot CLI hooks, the skill loads `agent-harness-reference` and the portability campaign check. It requires unit coverage for translation plus a real-harness smoke test for each affected harness.
- If `/build` handed over a validation record, Gate 4 re-runs it against the changed paths. Exit `1` or `2` is `CRITICAL_FAIL`.

### Trigger scripts

Run these from the root of a checkout of this repository:

```bash
uv run python .claude/skills/test/scripts/dx_trigger.py --help
uv run python .claude/skills/test/scripts/doc_accuracy_trigger.py --help
```

| Script | Decides | Flags | Exit codes |
| --- | --- | --- | --- |
| `dx_trigger.py` | Whether Gate 5 runs `dx-review` | `--changed-path`, `--effect`, `--classifier` | `0` decision printed as JSON, `2` classifier could not load |
| `doc_accuracy_trigger.py` | Whether Gate 5 runs the `doc-accuracy` axis | `--diff-base` (required), `--changed-path`, `--effect`, `--build-record`, `--classifier` | `0` decision printed as JSON, `2` classifier not loadable, blank diff base, or unreadable build record |

Both print a decision of `skip` or `activate` with a reason. On a skip, the gate records `DX REVIEW: SKIPPED` or `DOC ACCURACY: SKIPPED` and quotes the reason. An unknown `--effect` value fails closed.

This skill also ships the doc-accuracy scanner that Gate 5 runs: `doc_accuracy.py`, with `same_pr.py`, `pr_snapshot.py`, `csharp_holes.py`, and `csharp_literals.py` beside it. The [`technical-writing`](technical-writing.md) skill's `references/doc-accuracy.md` documents its phases, flags, and exit codes.

The `dx_trigger.py` effects are `cli-surface`, `public-api`, `onboarding-flow`, `agent-behavior`, `user-task-docs`, and `contributor-workflow`.

### Check style compliance

Folded from the former `style-enforcement` skill. It checks your code against the style rules in `.editorconfig`, `StyleCop.json`, and `Directory.Build.props`. It is not a gate. Procedure: [`style-enforcement.md`](../../src/claude/skills/test/references/style-enforcement.md).

#### Run it

The `test` skill loads this procedure when your request matches. To ask for it by name, say:

```text
Use the test skill's style-enforcement reference to check my staged files against .editorconfig.
```

The skill runs `check_style.py` and reports violations. To run it yourself from the root of a checkout of this repository:

```bash
uv run python .claude/skills/test/scripts/check_style.py --git-staged
```

#### What you get

A report in text, JSON, or SARIF. Each violation has a file, line, rule ID, message, and severity.

| Rule | Severity | Detects |
| --- | --- | --- |
| `STYLE-001` | warning | Line endings that differ from `end_of_line` |
| `STYLE-002` | warning | Tabs versus spaces, or the wrong indent size |
| `STYLE-003` | warning | Wrong charset or BOM |
| `STYLE-004` | info | Trailing whitespace when `trim_trailing_whitespace = true` |
| `STYLE-005` | info | Missing final newline when `insert_final_newline = true` |
| `STYLE-010` | warning | C# async method without the `Async` suffix, when `dotnet_naming_rule` is configured |

| Exit code | Meaning |
| --- | --- |
| `0` | All files compliant |
| `1` | Script error (invalid arguments or config parse failure). Treat it as blocked, not as a pass. |
| `10` | Violations detected |

#### Advanced use

```bash
uv run python .claude/skills/test/scripts/check_style.py --help
```

| Flag | Effect |
| --- | --- |
| `--target` | Directory or file to scan (default: current directory). |
| `--git-staged` | Check only staged files. |
| `--format` | `text` (default), `json`, or `sarif`. |
| `--output` | Write to a file instead of stdout. |
| `--severity` | Minimum severity to report: `error`, `warning` (default), or `info`. |
| `files` | Positional list of specific files. |

Examples:

```bash
uv run python .claude/skills/test/scripts/check_style.py src/models/User.cs src/services/Auth.cs
uv run python .claude/skills/test/scripts/check_style.py --target . --format sarif --output results.sarif
```

SARIF output can go to GitHub code scanning with `github/codeql-action/upload-sarif`.

##### Rule sources

The skill reads `.editorconfig` (all languages), `.stylecop.json` or `stylecop.json` (C#), and `Directory.Build.props` (.NET). It walks up from the target to find the root and merges inherited properties. It checks `end_of_line`, `indent_style`, `indent_size`, `charset`, `trim_trailing_whitespace`, and `insert_final_newline`.

##### Language support

| Support | Languages |
| --- | --- |
| Full, with naming rules | C# (Async suffix, interface prefix), Python (snake_case), PowerShell (Verb-Noun), JavaScript and TypeScript (camelCase) |
| Basic (line endings, indentation, charset) | Go, Rust, Java, Ruby, Markdown, YAML, JSON |

##### Suppression

Add an inline comment on the line before the code, or on the same line, to skip one rule. The scanner reads only `#` comments, so this works in languages such as Python, YAML, and PowerShell:

```text
# style-enforcement: ignore STYLE-001
```

Without an `.editorconfig` there are no rules to enforce. Run your formatter first, then run this check. Do not check generated files.

The skill is wired as a pre-commit hook with `--git-staged` and as a pre-PR check for agents. The [`technical-writing`](technical-writing.md) skill's doc accuracy procedure points here for complementary code style checks.

Reference: [`dotnet-monorepo-standards.md`](../../src/claude/skills/test/references/dotnet-monorepo-standards.md).

### Validator authority

Folded from the former `validation-authority` skill. When an upstream validator fails you, change your local config, not the validator's code. Procedure: [`validation-authority.md`](../../src/claude/skills/test/references/validation-authority.md).

#### Run it

In Claude Code, after a plugin install, run:

```text
/project-toolkit:test markdownlint fails MD013 on docs/generated/api.md
```

The agent loads the `validation-authority` reference when a validator fails. On other hosts, ask for it by name:

```text
Use the test skill's validation-authority reference to fix the markdownlint MD013 failure on docs/generated/api.md.
```

The skill classifies the validator, finds the conflicting rule, reads the tool's defaults, and changes your local config to match. It records why in a config comment.

#### Decisions

A decision for each failure:

| Scenario | Action | Example |
| --- | --- | --- |
| PSScriptAnalyzer rule fails | Update `.psscriptanalyzerrc.psd1` | Suppress `PSAvoidUsingWriteHost` with a rationale. |
| markdownlint rule fails | Update `.markdownlint.yaml` | Disable `MD013` line length for generated docs. |
| ESLint rule conflicts | Update `.eslintrc` | Override `no-console` for CLI tools. |
| Upstream tool has a bug | Flag it to the owner with a repro, add a workaround in config | Pin the tool version, suppress one rule. |
| Tool default changed after an upgrade | Align local config to the new default | Update config after a major version bump. |

If the validator is local and project-owned, you may change the tool. If it is upstream, change only local config and document each override. Suppress specific rules, not whole categories. After the change, paste the validator's exit status line. A claim that validation passes needs that pasted output.

#### Build Phase 2b decision record

In the [`build`](build.md) workflow, Phase 2b calls the `test` skill after `evidence-provenance` classifies each validation target. The reference then writes a decision record. For each target, the record combines the provenance category (`LOCAL`, `GENERATED`, `VENDOR`, `UPSTREAM`, `UNKNOWN`) with a diagnosis:

| Diagnosis | Meaning |
| --- | --- |
| `implementation-defect` | The local check has a real bug. |
| `local-config-defect` | Only the project's config needs to change. |
| `stale-generated-output` | A generated mirror drifted from its source. |
| `baseline-update` | A ratchet or baseline needs new entries. |
| `upstream-defect` | The vendored or upstream tool is wrong. |
| `relocation-no-semantic-change` | A test file moved or split under `tests/` with the same collected tests. |
| `unknown` | Evidence is insufficient. |

The record names the one `permitted_change_location` Phase 3 may edit. `GENERATED` permits only the canonical source. `VENDOR` and `UPSTREAM` never permit the target itself. An `unknown` category or diagnosis permits nothing and blocks further semantic edits until ownership evidence exists. A `baseline-update` must cite an existing policy file and justify every added entry.

Check the record from the root of a checkout of this repository:

```bash
uv run python .claude/skills/test/scripts/validation_record.py --record validation-authority-record.json --changed-path scripts/lint.py
```

| Flag | Meaning |
| --- | --- |
| `--record` | Decision record JSON. Required. |
| `--changed-path` | A path from the current changed-path list. Repeatable. |
| `--repo-root` | Repository root override. |
| `--trigger` | Path to a `validation_trigger.py` override. |

| Exit code | Meaning |
| --- | --- |
| 0 | The record passed. Phase 3 may edit the permitted locations. |
| 1 | The record has defects. The output names the blocking targets. |
| 2 | Configuration error: unreadable file, invalid JSON, the sibling `build` trigger could not load, or pytest is not installed. |

The script reports every field and coverage defect in one run. For `relocation-no-semantic-change`, it runs `pytest --collect-only -q` over the moved files and compares real test ids with the record. That collection imports test modules, `conftest.py` files, and installed pytest plugins, so run it only on a checkout you trust. The record file lives in a scratch directory, and the PR body carries its summary.

### Extending it

A seventh gate needs a `## Gate 7` section, a row in the Step 0 table, and a row in the output table, all together. A project that scores differently swaps the one `quality-grades` call.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |
| Hermes | Yes, in the `project-toolkit-delivery` pack only. A quality-only install has no `test` skill, so it has no style check. Install delivery to get it. |

## Related

- [`build`](build.md): write the change before you test it.
- [`review`](review.md): run it after `test`.
- [`ship`](ship.md): run pre-flight and open the PR.
- [`evidence-provenance`](evidence-provenance.md): classifies each validation target before the validator procedure decides.
- [`review`](review.md#taste-lints): file size, naming, logging, and complexity invariants.
- [`code-qualities-assessment`](code-qualities-assessment.md): design quality rather than style.
- [`security-scan`](security-scan.md): security findings rather than style.
- Source: [`SKILL.md`](../../src/claude/skills/test/SKILL.md)
- Style procedure: [`style-enforcement.md`](../../src/claude/skills/test/references/style-enforcement.md)
- Validator procedure: [`validation-authority.md`](../../src/claude/skills/test/references/validation-authority.md)
- Gate 5 procedure: [`doc-accuracy-gate.md`](../../src/claude/skills/test/references/doc-accuracy-gate.md)
- Rationale and maintenance notes: [`rationale-and-maintenance.md`](../../src/claude/skills/test/references/rationale-and-maintenance.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)

## Folded skills

Two skills are now procedures inside `test`. The names `style-enforcement` and `validation-authority` no longer resolve. Use the phrase in the third column.

| Former skill | Now | Say |
| --- | --- | --- |
| `style-enforcement` | `references/style-enforcement.md` | `check style compliance`, `validate editorconfig rules` |
| `validation-authority` | `references/validation-authority.md` | `should I change the validator`, `is this validator authoritative` |

### Script paths moved

No forwarding stub stays at the old paths. Folds 2 and 3 moved their scripts the same way. Edit any copy of the old path in your own configuration. Paths are relative to the plugin `skills/` folder.

| Old path | New path |
| --- | --- |
| `style-enforcement/scripts/check_style.py` | `test/scripts/check_style.py` |
| `validation-authority/scripts/relocation_collector.py` | `test/scripts/relocation_collector.py` |
| `validation-authority/scripts/relocation_evidence.py` | `test/scripts/relocation_evidence.py` |
| `validation-authority/scripts/trigger_recheck.py` | `test/scripts/trigger_recheck.py` |
| `validation-authority/scripts/validation_record.py` | `test/scripts/validation_record.py` |

A pre-commit hook or workflow step that copied the old style recipe passes `skills/style-enforcement/scripts/check_style.py` to `ptk_run.py`. After an upgrade, `ptk_run.py` finds no such file, prints `ptk_run: target is not a file under any plugin root`, and exits `2`. The hook then fails the commit and checks no style. Change the path to `skills/test/scripts/check_style.py`. The recipes in [`style-enforcement.md`](../../src/claude/skills/test/references/style-enforcement.md) already use it.

### Hermes and Muse upgrades

- Hermes: `style-enforcement` shipped in the `project-toolkit-quality` pack. `test` ships in `project-toolkit-delivery`. A user with only the quality pack loses the style check after a reinstall. Install the delivery pack to get it. No skill changed packs, but a quality-only user must now install delivery. ADR-115 Decision 6 asks for an owner decision when a move changes what users install. No such decision is recorded for this fold, and the pull request body flags it.
- Muse and Muse Code: the install steps never remove a folder that the new tree no longer holds. Move the `style-enforcement` and `validation-authority` folders out of the active skills root. [Install on every host](../training/install-on-every-host.md) has the commands.

Rollback: revert the fold PR.
