# review

Reviews your branch or pull request before merge. It runs a spec-compliance gate first, then the review axes that match the risk of your diff, and gives you one final verdict with a findings table.

## When to use it

- You finished `/test` and want a verdict before you merge.
- You want the diff checked against the spec or the PR's acceptance criteria.
- You want a quick pre-push quality check on working changes, taste lints, a golden principles scan, or a check for security-critical files. See [Folded skills](#folded-skills).
- Trigger phrases: `/review` (optionally followed by a branch or PR), `review before merge`, `run the pre-push quality gate`, `full pre-push review`, `run taste lints`, `scan golden principles`.

## When not to use it

- You want one quality check on its own: use [`code-qualities-assessment`](code-qualities-assessment.md) or the [`technical-writing`](technical-writing.md) skill's doc accuracy procedure directly. For a full review, let `review` select them.
- You want to prove the change works: use [`test`](test.md).
- You want to run pre-flight checks and open the PR: use [`ship`](ship.md).
- You want to answer reviewer comments on a PR: use [pr](pr.md).

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:review 1234
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/review 1234`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /review skill to ...`.

With no argument, `review` reviews the current branch against the base branch. It reads the base of the branch's PR with the [`github`](github.md) skill's `get_pull_requests.py --current-branch`. With no PR, it falls back to `main`. It reports the base it used and why.

## What you get

You get a findings table with one row per axis, a final verdict line, and an optional marker commit.

| Output | Details |
| --- | --- |
| Findings table | Columns: Axis, Verdict, Selection, Emoji, Summary. Skipped axes show their reason. |
| Final verdict | `PASS`, `WARN`, `CRITICAL_FAIL`, or `UNKNOWN`, merged from all axes. |
| Correctness row | An always-on `correctness` row from the code-review pass. The skill gives the reviewer the path of its review contract. |
| Citation preflight line | The result of the check that runs before the axes, printed under the table. Hermes has no such line. |
| CodeQL status line | Printed under the table when the `security` axis ran. |
| Finding details | Severity, category, kind, `file:line`, and a one-sentence fix. The **kind** names the mistake in a few fixed words, such as `unscoped query` or `workaround comment`. The skill tells the reviewer to use the words in its table of kinds, so you can count repeats. Every CRITICAL and IMPORTANT finding has a kind. A `New kind:` line after the findings names each kind that the review had to coin. Its words can differ between reviews until a maintainer adds the row. |
| Flagged notes | After round 1 only: findings that do not count toward the verdict. |
| Not run | The last section of every report: each axis, check, or guard break that did not run, and why. It says `none` when everything ran. |
| Marker commit | An empty commit on top of the reviewed tip, written only on a PASS, or a WARN where every WARN was acknowledged. Never written when the citation preflight did not run. |

How the verdict forms:

- Each axis ends with a verdict line. An axis that crashes or prints something unparseable counts as `UNKNOWN`.
- Any failing token (`CRITICAL_FAIL`, `REJECTED`, `FAIL`, `NEEDS_REVIEW`, `NON_COMPLIANT`) gives `CRITICAL_FAIL`.
- Otherwise any `WARN` or `PARTIAL` gives `WARN`, then any `UNKNOWN`, `DID_NOT_RUN`, or unrecognized token gives `UNKNOWN`. All `PASS` gives `PASS`.
- `UNKNOWN` never hides a real finding. `WARN` plus `UNKNOWN` merges to `WARN`.

Hand-off (ADR-123): Writes `review-marker`. Next: [`ship`](ship.md). `metadata.inputs` and `metadata.outputs` in the skill's frontmatter declare the same data.

## Advanced use

### Stages

Before Stage 1, `citation_preflight.py` looks for `path:line` citations in other files that your diff made stale. A stale citation ends the review with `CRITICAL_FAIL` before any axis runs, so commit the fix and run `review` again. If the check cannot run, `review` tries it once more, then adds `UNKNOWN` to the verdict and writes no marker. A repository whose base branch has no `scripts/validation/citation_reverse_pass.py` passes this step. Hermes does not ship the script, so `review` there runs no citation check, and pre-push can still find a stale citation after the marker.

1. The selected local-only axes run first, before any model call. A local `FAIL` ends the review with `CRITICAL_FAIL`: every model axis shows `SKIPPED`, and the report lists the local findings. Fix them and run `review` again. `WARN` and `UNKNOWN` do not stop it. After round 1, a `FAIL` that lists only old defects does not stop it either. `code-qualities-assessment` runs as a sibling skill. The `doc-accuracy` axis runs the `technical-writing` skill's doc accuracy procedure. `golden-principles` and `taste-lints` run from this skill's own scripts and follow [Golden principles](#golden-principles) and [Taste lints](#taste-lints). In a repository without `.agents/governance/golden-principles.md`, a new shell script yields `WARN` on the `golden-principles` axis, not `FAIL`.
2. Stage 1 is the `spec-compliance` gate. A Stage-1 `CRITICAL_FAIL` stops the review. Every Stage-2 axis shows `SKIPPED`. A Stage-1 `UNKNOWN` (no spec found) does not stop it.
3. Stage 2 runs the axes that `select_axes.py` picks from the changed paths and diff effects. `analyst` always runs. Callers can pin more axes.
4. A deep review runs every canonical axis. Ask for a "deep" or "full" review, or run it as a pre-merge gate.

The canonical axes are `analyst`, `architect`, `qa`, `security`, `devops`, `roadmap`, `reliability`, `observability`, `agent-safety`, `decision-rigor`, and `code-quality`. Each has a prompt at `references/<axis>.md`.

Before the `code-quality` axis endorses a refactor as a design improvement, it names the policy owners before and after and traces a realistic change across the affected boundaries. It looks for a current consumer of each new seam and checks claims of independent testability separately from behavior parity. File size alone does not decide the review.

The `code-quality` axis also checks the changed code for unnecessary work: a query per row, redundant work, wasteful allocation, and a blocking call where the codebase is async. It reports a comment that defends a workaround ("hack for now"), because the next reader copies the workaround and its stale reason. A comment that states why an invariant holds is exempt. So is a comment that names a defect in an outside product, with its tracking link or the version that removes the need.

The `qa` axis names three silent failures beside the empty catch block: a missing soft-delete filter, a default that masks a changed upstream contract, and a multi-write path that lost its transaction. It also breaks each new guard. In a scratch copy, it makes one change that should trip the guard's test, confirms that the test fails, and restores the file. A change that matches zero or two places is not evidence. A test that still passes is a finding. The break needs a shell with no credentials, no network, and no writes outside the copy. The one exception is a guard that stops no delete, write, send, or command, in code that the reviewer knows you wrote. A reviewer with no such shell lists the guard under **Not run**.

### Rounds

`review` runs each axis once per invocation. If you chain "fix, then re-review", end that loop at 5 rounds. In round 5, `PASS` ships. Any other verdict is not a stop: fix the open findings inside the brief, run `claim_fresh_invocation.py claim`, and start one fresh invocation per brief on exit 0. The claim is a file per brief in the clone's git directory, so a caller that loses its context cannot start a second fresh invocation. A human gets every open finding only when a fix needs a step outside the brief, any round has no counted finding and only an unrecoverable `UNKNOWN` axis, or the claim does not exit 0. The record is local to one clone, and its default key is the branch, so a brief that changes branch names a `--key` at its start; after a human checkpoint, `claim_fresh_invocation.py reset` clears it. Exit codes: `resources/round-cap.md`. Never acknowledge your own `WARN` to ship. After round 1, only defects the diff introduced and unmet acceptance criteria count. The rest become flagged notes.

### The marker

A passing review writes an empty commit. Its body holds the review report. Its trailers are `Reviewed-By: /review@<axis-list> on <reviewed-tip-sha>` and `Review-Artifact: sha256:<digest>`. New code on top makes the marker stale. `ship` reads it.

### Scripts

See the [script purposes and exit codes](../../src/claude/skills/review/resources/review-reference-notes.md). Run the following commands from the repository root.

```bash
uv run python .claude/skills/review/scripts/citation_preflight.py --help
uv run python .claude/skills/review/scripts/select_axes.py --help
uv run python .claude/skills/review/scripts/validate_review_marker.py --help
uv run python .claude/skills/review/scripts/review_depth_tier.py --help
uv run python .claude/skills/review/scripts/validate_findings_scope.py --help
uv run python .claude/skills/review/scripts/detect_infrastructure.py --help
uv run python .claude/skills/review/scripts/taste_lints.py --help
uv run python .claude/skills/review/scripts/scan_principles.py --help
uv run python .claude/skills/review/scripts/claim_fresh_invocation.py --help
```

| Script | Purpose | Exit codes |
| --- | --- | --- |
| `citation_preflight.py` | Finds citations your diff made stale, with the base branch's own checker. Reads commits, not uncommitted edits. Flags: `--base-branch`, `--repo-root`. | `0` clean, or no checker on the base branch, `1` stale citations, `2` check did not run, such as a base branch that is not fetched |
| `select_axes.py` | Picks axes. Flags: `--changed-path`, `--effect`, `--pin`, `--deep`, `--references-dir`. Prints JSON. | `0` selection printed, `2` unknown pinned axis or no references directory |
| `validate_review_marker.py` | Checks the SHA-bound marker. Flags: `--ref`, `--base-ref`, `--require-axis`, `--digest REPORT_FILE`, `--repo-root`, `--references-dir`. `--isolation STREAM_JSONL` (with `--out`, `--allowed-tools`) reads a path 2 `claude -p` reviewer's stream-json output, writes its answer, and reports open channels for outside context: hooks, MCP servers, tools outside Read, Grep, Glob, auto-memory, skills. | `0` valid, `1` missing, stale, or bad, `2` config error. `--isolation`: `0` isolated, `1` a channel was open (no marker), `2` no `init` or `result` event, an `init` without its tool, MCP, or skill list, or `--out` unwritable (axis `UNKNOWN`) |
| `review_depth_tier.py` | Reads a diff on stdin and prints a depth tier as JSON. Flag: `--exclude GLOB`. | `0` tier printed, `2` no diff headers |
| `validate_findings_scope.py` | Marks findings outside the PR diff. Flags: `--worktree`, `--base-branch` (`main` or `origin/main`), `--text`, `--emit-adjusted-text`, `--frozen`. | `0` all in scope, or diff empty or unavailable, `1` some out of scope, `2` no input, or `--base-branch` names no commit (scope check did not run) |
| `detect_infrastructure.py` | Lists security-critical and high-risk changed files. See [Security-critical file detection](#security-critical-file-detection). | `0` finished, `1` blocked under `--require-security-review`, `3` git unreadable under that flag |
| `taste_lints.py` | Taste lints with remediation text. See [Taste lints](#taste-lints). | see that section |
| `claim_fresh_invocation.py` | The [claim script](../../src/claude/skills/review/scripts/claim_fresh_invocation.py) records the one fresh invocation per brief as a file in the git common directory. Actions: `claim`, `reset` (human checkpoint only). Flags: `--key`, `--repo`. | `0` claimed or reset, `1` already used, `2` not a repository or no key, `3` record unreadable or unwritable |
| `scan_principles.py` | Golden principle scan. See [Golden principles](#golden-principles). | `0` clean, `1` script error, `10` violations |

The skill also ships `codeql_local_scan.py`, `codeql_prestep.py`, and `codeql_scanner_guard.py` for the CodeQL pre-step of the `security` axis. `citation_preflight.py` also uses the command runner in `codeql_scanner_guard.py`.

### Other behavior

- If a host has no agent for an axis, `review` falls back to a general-purpose agent. The axis prompt drives the review.
- With no subagent tool, each axis runs in a fresh `claude -p` process, or else in your session. A review run only in your session never writes the marker.
- The `claude -p` reviewer runs with `--safe-mode`, no settings sources, hooks off, no MCP servers, no skills, and only Read, Grep, and Glob, so no memory hook or plugin can add context from another session. `validate_review_marker.py --isolation` must exit `0` for every such axis before a marker is written.
- Every axis input starts with `CONTEXT_MODE: full`, `summary`, or `partial`. An axis cannot return `PASS` on evidence it never saw.
- When the `devops` axis runs on a diff that changes CI itself (a workflow, a composite action, a script a workflow runs, or a file a job loads as input), it does not accept a green run as proof. It checks for coverage loss, events the pull request run never exercised, and other workflows that consume the change. It returns `WARN` when a gate is dropped without evidence of equivalent coverage, or when evidence cannot answer a check about changed behavior. A version bump of a pinned action with no other edit, or a comment-only edit, gets a note, not a `WARN`. A Markdown or data file that a job loads as input to its logic counts as a CI input. A file that a workflow only lints, link-checks, or path-filters does not. By path, `review` selects `devops` for CI files such as those under `.github/workflows/` and `.github/actions/`. A script-only change reaches it through a diff effect, a pin, or a deep review. The method is in [`ci-change-validation.md`](../../src/claude/skills/review/resources/ci-change-validation.md).

### Pre-push quality gate

Judges your working changes on six PR quality axes (security, QA, analyst, architect, DevOps, roadmap), or on one axis you name. It merges the verdicts into one answer about whether the branch is safe to push.

> [!NOTE]
> Each axis reads its criteria from the [`review`](review.md) skill's `references/<axis>.md`, so this gate and `/review` judge the same things. The JSON output schema is [`.agents/schemas/pr-quality-gate-output.schema.json`](../../.agents/schemas/pr-quality-gate-output.schema.json). The skill also cites [`.claude/lib/ai_review_common/verdict.py`](../../src/claude/lib/ai_review_common/verdict.py) for its merge rules. These files live in the `rjmurillo/ai-agents` repository. The skill is written for contributors to that repository.

#### When to use it

- You want one pre-push verdict across all six axes.
- You want one axis only, such as a security pass on your diff: ask for the security axis only.
- You say `run the pre-push quality gate`, `full pre-push review`, `run all the quality gates`.

#### When not to use it

- You want the pre-merge gate: run `/review`, the main flow of this skill. This procedure reads working changes, not the PR.
- You want an inline security review of a snippet: use [`security-review`](security-review.md) instead.

#### Quick start

Ask for it in plain words. The `review` skill reads `resources/pr-quality.md` and follows it:

```text
Use the review skill to run the pre-push quality gate on my working changes against main.
Use the review skill to run the pre-push quality gate, qa axis only.
```

The axis names are `security`, `qa`, `analyst`, `architect`, `devops`, or `roadmap`. The base branch defaults to `main`.

#### What you get

For each axis, a block that starts with `AXIS:` and `VERDICT:`, then findings that cite `path:line`, then a JSON block that names the axis. With more than one axis, a summary table follows:

```text
| Agent | Verdict | Status | Key Findings |
|-------|---------|--------|--------------|
| Security | [verdict] | [emoji] | [summary] |
| ...      |           |         |           |

FINAL VERDICT: [PASS|WARN|UNKNOWN|CRITICAL_FAIL]
```

| Final verdict | What to do |
| --- | --- |
| `PASS` | Safe to commit and push. |
| `WARN` | Review the findings. Address them if time permits. Safe to push. |
| `UNKNOWN` | An axis did not evaluate. Find which one and re-run. Do not treat this as `PASS`. |
| `CRITICAL_FAIL` | Fix the blocking issues before you push. |

The output ends with a **Not run** section. This gate runs only read-only git commands, so it never runs tests or breaks a guard, and it lists each new guard there.

If the change set is empty, the skill prints `PASS` and stops. The count includes untracked files, so a branch of only new files is not empty.

#### Advanced use

How a run works:

1. The skill accepts the base only when it matches `^[A-Za-z0-9._/-]+$` and does not start with `-` or `/`. It resolves the base to a commit, then takes the merge base with `HEAD`. Either command failing, or exiting nonzero, stops the run.
2. It counts changed files, tracked plus untracked, and takes the diff once.
3. For each selected axis, it reads that axis's criteria file and judges the same diff. Findings are additive: a failed axis does not stop the run.
4. With more than one axis, it merges the verdicts.

Merge rules (canonical source: `merge_verdicts` in [`.claude/lib/ai_review_common/verdict.py`](../../src/claude/lib/ai_review_common/verdict.py)):

| Tokens present | Final verdict |
| --- | --- |
| Any `CRITICAL_FAIL`, `REJECTED`, `FAIL`, `NEEDS_REVIEW`, or `NON_COMPLIANT` | `CRITICAL_FAIL` |
| Any `WARN` or `PARTIAL`, and no critical token | `WARN` |
| Any `UNKNOWN`, `DID_NOT_RUN`, or unrecognized token, and no critical or warn token | `UNKNOWN` |
| All `PASS` or `COMPLIANT` | `PASS` |
| No input | `UNKNOWN` |

[pr](pr.md) points local quality gates here before a push. `review` stays the pre-merge gate and writes the marker that [`ship`](ship.md) validates.

To add a seventh axis, add its criteria file to the `review` skill's references. Then, in `src/claude/skills/review/resources/pr-quality.md`, add one row to the Axes table and one to the summary table, and run `uv run python build/scripts/build_all.py`.

### Security-critical file detection

Checks a list of changed files against known security-critical patterns. It tells you whether a change needs the security agent. It only detects. It does not scan source code for vulnerabilities.

#### When to use it

- You are about to commit changes that may touch infrastructure or security files.
- You want a pre-commit or CI gate for security-sensitive paths.
- You need to know whether a security agent review is warranted.
- Trigger phrases: `scan for security changes`, `check security-critical files`, `does this change need security review`, `do I need a security review`, `check infrastructure changes`, `did I touch security-critical files`.

#### When not to use it

- You want to scan source for injection patterns: use [`security-scan`](security-scan.md).
- You already know you need a review, or you need threat modeling or in-depth auth review: use the [`security`](../agents/security.md) agent directly.

#### Quick start

The agent loads `review` when your request matches, and [`autoplan`](autoplan.md) routes "did I touch security-critical files" questions to it. To ask for it by name, say:

```text
Use the review skill to check my staged files and tell me whether the security agent needs to review them.
```

The skill lists each match with a risk level. For a CRITICAL match it tells you to delegate to the security agent.

#### What you get

When files match:

```text
=== Security Review Detection ===

CRITICAL: Security agent review REQUIRED

Matching files:
  [CRITICAL] .github/workflows/deploy.yml
  [CRITICAL] src/Controllers/AuthController.cs
```

When nothing matches, it prints `No infrastructure/security files detected.`

| Level | Meaning | Action | Example patterns |
| --- | --- | --- | --- |
| CRITICAL | Immediate security implications | Review required | `.github/workflows/*`, git hook config (lefthook, `.husky/*`), [`scripts/validation/git_hook_policy.py`](../../scripts/validation/git_hook_policy.py), [`scripts/validation/adr_debate_evidence.py`](../../scripts/validation/adr_debate_evidence.py), `**/Auth/**`, `**/Security/**`, `*.env*`, `*.pem`, `*.key`, `*secret*` |
| HIGH | Potential security impact | Review recommended | `build/**/*.ps1`, `scripts/**/*.sh`, `Dockerfile*`, `docker-compose*`, `**/Controllers/**`, `appsettings*.json`, `*.tf`, `*.tfvars`, `*.bicep` |

#### Advanced use

Run the detector from the root of a checkout of this repository:

```bash
uv run python .claude/skills/review/scripts/detect_infrastructure.py --files .github/workflows/ci.yml src/auth/login.cs --json
```

| Flag | Meaning |
| --- | --- |
| `--files` | Changed file paths to analyze. |
| `--use-git-staged` | Analyze staged files from git. |
| `--files-from-stdin` | Read NUL-delimited changed paths from stdin. |
| `--json` | Output results as JSON. |
| `--require-security-review` | Exit 1 on a CRITICAL finding unless `--ref` carries a security review marker. Exit 3 when git cannot answer. |
| `--ref` | Commit whose marker is checked. Default `HEAD`. |
| `--base-ref` | Ref a merge above the marker must pull from. Default `origin/main`. |
| `--diff-base` | Commit the changed files are measured from. A CRITICAL file that changed only plain comments then needs no marker. |
| `--repo-root` | Repository root. Default is the current directory. |

`--files`, `--use-git-staged`, and `--files-from-stdin` are mutually exclusive.

| Exit code | Meaning |
| --- | --- |
| 0 | Detection finished. Matches print a warning that does not block. |
| 1 | `--require-security-review` is set and a CRITICAL file has no valid marker. |
| 3 | `--require-security-review` is set and git could not answer. An unanswered check never counts as a marker. |

Without `--require-security-review`, the script always exits 0, so advisory use stays non-blocking. In CI, pipe `git diff --no-renames --name-only -z "$BASE_SHA" "$HEAD_SHA"` into `--files-from-stdin`, because CI checkouts have no staged diff. To change what counts as critical or high, edit `CRITICAL_PATTERNS` and `HIGH_PATTERNS` in the script.

Delegation to the security agent uses the host's subagent tool. If the host has none, run the review yourself in the session.

### Taste lints

Runs custom lints for file size, naming conventions, function complexity, and skill prompt size. Each error message is written as a remediation instruction an agent can follow, so the fix is in the report.

#### When to use it

- You are writing or editing source files and want to catch taste violations early.
- You are preparing code for a pull request.
- You are adding new files and want the names checked.
- You say `run taste lints`, `check file size`, `check naming conventions`, `lint taste invariants`, or `taste lint report`.

#### When not to use it

- Style rules from `.editorconfig` such as line endings and indentation: use [`test`](test.md#check-style-compliance) instead.
- A full pre-merge review: run `/review`. It runs this procedure as one of its four local quality axes.

#### Quick start

The agent loads `review` when your request matches. To ask for it by name, say:

```text
Use the review skill to run taste lints on the files I changed against origin/main.
```

The skill runs `taste_lints.py`, reads the `AGENT_REMEDIATION` blocks, applies the suggested fixes, and reruns to confirm. To run it yourself from the root of a checkout of this repository:

```bash
uv run python .claude/skills/review/scripts/taste_lints.py --git-staged
```

#### What you get

A report that lists every scanned file count and violation count. Each violation has an `AGENT_REMEDIATION` block with an actionable fix.

| Exit code | Meaning |
| --- | --- |
| `0` | Clean |
| `1` | Script error (bad arguments, file not found) |
| `10` | Violations detected |

The four rules:

| Rule | Check | Severity |
| --- | --- | --- |
| `file-size` | 301 to 500 lines warns. 501 or more is an error. | warning, error |
| `naming` | `snake_case` for Python, `kebab-case` for skill directories and YAML files, `PascalCase` for PowerShell, `UPPER_CASE` for constants, `invoke_` prefix for hook scripts. | per violation |
| `complexity` | Functions over cyclomatic complexity 10 need decomposition. | per violation |
| `skill-size` | Skills over 500 lines need progressive disclosure. | per violation |

Naming exceptions: a YAML stem may hold dot-separated kebab-case segments (`ci.pr.yml`), a leading dot is valid (`.coderabbit.yaml`), and `__init__.py` and `__main__.py` are exempt from `snake_case`. A suggested name that cannot start with a letter gets an `item` prefix, so `1config.yml` becomes `item-1config.yml`.

#### Advanced use

```bash
uv run python .claude/skills/review/scripts/taste_lints.py --help
```

| Flag | Effect |
| --- | --- |
| `--git-staged` | Lint staged files. |
| `--diff-scope BASE_BRANCH` | Lint only files changed in `git diff --name-only BASE_BRANCH...HEAD`. |
| `--directory`, `-d` | Lint every scannable file in a directory. |
| `--format` | `text` (default) or `json`. |
| `--max-violations` | Text output lists at most this many violations, errors first (default 100, `0` lists all). The summary counts every violation. JSON is never cut. |
| `--rules` | Comma-separated rules to run: `file-size`, `naming`, `complexity`, `skill-size`. Default is all. |
| `files` | Positional list of files. |

Examples:

```bash
uv run python .claude/skills/review/scripts/taste_lints.py --diff-scope origin/main --format json
uv run python .claude/skills/review/scripts/taste_lints.py --rules file-size,naming --directory src/
```

To suppress one rule for a file, add a comment:

```python
# taste-lint: ignore file-size
```

Valid rule names for suppression: `file-size`, `naming`, `complexity`, `skill-size`.

The idea comes from OpenAI's harness engineering write-up, which uses custom lints so error messages carry remediation instructions into agent context. `review` runs this procedure during Stage-2 review.

### Golden principles

Scans your repository for violations of the mechanically enforced golden principles. Each violation comes with remediation instructions that an agent can act on directly.

#### When to use it

- You are preparing a PR and want to catch violations early.
- You run periodic garbage collection scans.
- You are auditing a domain or directory for compliance.
- You are adding new files to the repository.
- You say `scan golden principles`, `check principle compliance`, `golden principle violations`, `run garbage collection`, or `audit principles`.

#### When not to use it

- You only need code-level invariants such as file size, naming, or complexity, or you are running pre-commit checks on staged files: use [`taste-lints`](#taste-lints) instead.
- You want to grade domains across architectural layers or produce quality trend reports: use [`quality-grades`](quality-grades.md) instead.

#### Quick start

The agent loads `review` when your request matches. To ask for it by name, say:

```text
Use the review skill to run the golden principles scan on the .claude/skills directory and fix any violations.
```

The agent runs the scanner, reads the `AGENT_REMEDIATION` blocks in the output, applies the suggested fixes, and re-runs the scan to confirm.

#### What you get

The scanner prints violations with the principle ID and an `AGENT_REMEDIATION` block for each one. The report lists the scanned file count.

| Exit code | Meaning |
| --- | --- |
| `0` | No violations found. |
| `1` | Script error (bad arguments, file not found). Treat it as blocked, not as a pass. |
| `10` | Violations detected. Report each with its principle ID and remediation. |

#### Advanced use

##### Rules

| Rule | Principle | What it checks |
| --- | --- | --- |
| `script-language` | GP-001 | No new `.sh` or `.bash` files. |
| `skill-frontmatter` | GP-003 | `SKILL.md` has the required frontmatter fields. |
| `agent-definition` | GP-004 | Agent `.md` files have the required sections. |
| `yaml-logic` | GP-005 | No inline logic in workflow YAML. |
| `actions-pinned` | GP-006 | GitHub Actions are pinned to a SHA. |

GP-002, GP-007, and GP-008 are enforced by existing tools (git hooks and [`taste-lints`](#taste-lints)), not by this scanner.

##### Repository opt-in for GP-001

GP-001 is a repository policy, not a code check. It is an error when the scanned repository has `.agents/governance/golden-principles.md` at its root. A `--diff-scope` scan also counts that file at the base commit, so a branch cannot exempt itself by deleting it. Without that file, a new `.sh` or `.bash` file is a warning, and the scan exits 0. In `/review`, that warning maps to `WARN`, not `FAIL`. The JSON output reports the state as `principles_adopted`. The other rules apply in every repository.

##### Run the scanner

Run it from the root of a checkout of this repository:

```bash
uv run python .claude/skills/review/scripts/scan_principles.py --help
```

The script takes optional file paths plus these flags:

| Flag | Meaning |
| --- | --- |
| `--directory`, `-d` | Scan all files in a directory. Defaults to the repo root. |
| `--diff-scope BASE_BRANCH` | Scan only files changed in `git diff --name-only BASE_BRANCH...HEAD`. |
| `--format {text,json}` | Output format. Defaults to `text`. |
| `--rules` | Comma-separated rules to run. Defaults to all. |
| `--output`, `-o` | Write output to a file instead of stdout. |

Examples:

```bash
uv run python .claude/skills/review/scripts/scan_principles.py --directory .claude/skills/
uv run python .claude/skills/review/scripts/scan_principles.py --diff-scope origin/main --format json
uv run python .claude/skills/review/scripts/scan_principles.py --rules script-language,skill-frontmatter
uv run python .claude/skills/review/scripts/scan_principles.py --output scan-results.json --format json
```

##### Suppress a rule

Add a comment in the file header to suppress one rule:

```python
# golden-principle: ignore script-language
```

Valid rule names are `script-language`, `skill-frontmatter`, `agent-definition`, `yaml-logic`, and `actions-pinned`.

##### Chaining and configuration

`review` runs this procedure as one of its four local quality axes. The principle text lives in [`.agents/governance/golden-principles.md`](../../.agents/governance/golden-principles.md). A vendored install without that file loses the canonical text, but the bundled scanner still applies its built-in checks for GP-003 through GP-006 to your files. GP-001 is a warning there; see Repository opt-in for GP-001.

## Folded skills

Four skills that `review` already routed to are now procedures inside it. The skill names no longer exist, so a typed `/pr-quality`, `/security-detection`, `/taste-lints` or `/golden-principles` does not resolve. Use the phrase in the second column.

| Former skill | Now | Say |
| --- | --- | --- |
| `pr-quality` | `resources/pr-quality.md` | `run the pre-push quality gate`, `full pre-push review` |
| `security-detection` | `resources/security-detection.md` | `did I touch security-critical files` (autoplan routes it to `review`) |
| `taste-lints` | `resources/taste-lints.md` | `run taste lints` |
| `golden-principles` | `resources/golden-principles.md` | `scan golden principles` |

Why: `review` already routed to each folded skill, so four catalog entries and four descriptions bought no extra routing. Two other callers existed: `build` step 2 called `taste-lints`, and the Hermes pack shipped `taste-lints` and `golden-principles` on their own. Both now resolve to `review` (see Where it runs for the Hermes cost). Alternatives that were not taken: keep the four skills (four description budgets for one front door), or fold only `pr-quality` (leaves three skills that `review` calls by name). Rollback: revert the fold PR. Script and axis ids did not change.

Cost: `pr-quality` ran under a read-only `allowed-tools` list of five git commands. `review` grants `Bash(*)`, so the limit is now the `Tool limits` section of `resources/pr-quality.md`, and `tests/skills/review/test_pr_quality_tool_limits.py` pins it. `security-detection` also lost its `model: haiku` pin, so it runs on the model of `review`.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |
| Hermes | Yes, in the delivery pack since 2026-12-15. Six axis prompts name reading lists in `decision-critic`, `chestertons-fence`, and `observability`; the reviewer skips a list when the knowledge or quality pack that holds it is not installed. The guarded local CodeQL scan reports `SKIPPED` on Hermes, also when the quality pack is installed: `codeql-scan` ships in the quality pack, and `review` looks for it in its own pack only. |

## Related

- [`test`](test.md): run it before `review`.
- [`ship`](ship.md): runs pre-flight checks and requires the review marker.
- [pr](pr.md): answers review comments and gives a completion-gate verdict.
- [`analyst`](../agents/analyst.md): the axis that always runs.
- Source: [`SKILL.md`](../../src/claude/skills/review/SKILL.md)
- Axis prompts: [`spec-compliance.md`](../../src/claude/skills/review/references/spec-compliance.md)
- Folded procedures: [`pr-quality.md`](../../src/claude/skills/review/resources/pr-quality.md), [`security-detection.md`](../../src/claude/skills/review/resources/security-detection.md), [`taste-lints.md`](../../src/claude/skills/review/resources/taste-lints.md), [`golden-principles.md`](../../src/claude/skills/review/resources/golden-principles.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
