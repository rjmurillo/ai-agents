# ship

Runs four pre-flight checks, pushes the reviewed branch, and creates or reuses a PR through the bundled driver scripts. On a contributor branch, it validates and reports without pushing. Works on GitHub and Azure DevOps.

## When to use it

- Your change has been through [`review`](review.md) and you want to open the PR.
- You say `ship it`, `ship this branch`, `run pre-flight and open the PR`, or `is this ready to ship`.
- You ask about a `/ship` run: a check, the review marker, the push, the PR, or a report line.

## When not to use it

- You have uncommitted changes. Commit them before you run `ship`.
- You want the review axes themselves to run: use [`review`](review.md).

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:ship --base main
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/ship`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /ship skill to ...`. To pick a target branch, pass `--base <branch>`. Without it, the scripts use an open PR's target or the origin default.

> [!NOTE]
> On a branch you own, `/ship` needs a SHA-bound `/review` marker commit on `HEAD`. Run [`review`](review.md) first, and keep the working tree clean afterward. `ship --draft` skips the marker check only for a new draft PR or an open PR the host confirms is a draft. An existing ready PR or unknown draft state still requires the marker.

## What you get

A ship report:

```text
HOST: github|ado
MODE: owner|contributor
PR-AT-PREFLIGHT: none|#<number>

CHECKS: <each CHECK line, plus security and tests; declared review axes>
RESULT: SHIPPED|VALIDATED|BLOCKED
PR: <PR line, or "existing, not modified">
WARNINGS: <non-blocking concerns>
```

| Result | Meaning |
| --- | --- |
| `SHIPPED` | All blocking checks passed on the published head, and a PR was created or reused |
| `VALIDATED` | Contributor mode: checks ran, no marker commit, no PR created, nothing merged |
| `BLOCKED` | A blocking check failed, or a deferred pipeline check failed after PR creation |

Hand-off (ADR-123): Writes `pull-request`. It is the last lifecycle step. `metadata.inputs` and `metadata.outputs` in the skill's frontmatter declare the same data.

## Advanced use

**Mode detection.** `ship_detect.py` reads the origin host, branch, base, HEAD, and open PR. The parsed host selects GitHub or Azure DevOps. An open PR owned by someone else selects contributor mode. A failed query stops the run. In contributor mode, the skill never writes a marker, pushes, creates a PR, or merges.

**The four checks.** `ship_preflight.py` checks the working tree, review proof, and pipeline. The model runs [`security-scan`](security-scan.md) and delegates tests.

1. **Pipeline health.** An open PR must have green required checks on its current head. On GitHub the script checks `RequiredState` and `AllPassing`. On Azure DevOps it checks blocking build policies against the current merge commit. Pending checks use a stored 30-minute deadline. With no open PR, the script returns `DEFERRED` until after publish.
2. **Security posture.** A new CWE finding or secret in the diff blocks shipping.
3. **Reviewed on this SHA.** The marker must bind the reviewed head. Commit a dirty tree and run `/review` again. Report only the declared axes; an omitted axis is `NOT RUN`, written literally. `/review` is risk-selected, so a marker that declares a subset passes unless a required axis is missing. When the check fails, the report names the validator's cause: no marker, a stale marker, or a required axis the marker does not declare. Use `--require-axis <axis>` when policy requires one. In contributor mode, run the review axes without committing a marker and attest to the axes, verdict, and HEAD.
4. **Tests passing.** All tests green, with no unjustified skips.

**Publish pushes the reviewed commit.** The push names the commit id on the `HEAD:` line, not the branch, so a commit made after the review check stays local. A `WARNING:` line names that commit. Review it, then publish again.

**A slow pre-push hook can outlast publish.** By default the whole `ship_pr.py publish` call has a 540-second budget and the push gets about 7 minutes. `--background` lets the push take up to an hour. Pass it only when you run publish as a background command with a time limit above 69 minutes. The skill does not pass it for you.

**A failed push saves its output.** When the push fails, `ship_pr.py publish` writes what git and the pre-push hook printed to a file in `.project-toolkit/scratch/` and names it on a `PUSH_LOG:` line before the `STOP:` line:

```text
PUSH_LOG: .project-toolkit/scratch/push-log-<id>.txt
STOP: push-failed error: failed to push some refs to ...
```

The file starts with the pushed commit and the outcome, then has a `== stdout ==` and a `== stderr ==` section. Look for the failed hook job in both: lefthook prints job output to stdout. After a timeout or an interrupt it holds only what was printed so far. A successful push writes no file, and neither does a publish killed with SIGKILL. Secrets are redacted by pattern, and by the values of credential-named environment variables that have 8 or more characters. A pattern can miss one, and a quoted value that goes on in later lines that hold spaces is masked only in part, so read the file before you paste from it. `***` and `[redacted: <reason>]` mark a removed value, and a URL loses its user and password with no mark. Ordinary text can go too: the first word after a credential name and a colon or an equals sign, also when it starts the next line. When an open quote, an open bracket, or a YAML `|` or `>` comes first, the rest of that line can go, and so can the next line and every later line that is deeper than the line with the name. A heading that ends in such a name and a colon, such as `check-secret:`, also counts as a name: when a cut-off value such as `{'token': 'abc...` is below it, every later line that is deeper than the heading can go. From a URL with an `@` in its path, such as an action reference, all text after `://` can go. A private key with no end line takes the rest of its section, so a section that names no failed job does not prove that none failed. Never commit the file. Each section keeps about its last 20,000 lines. Nothing removes old logs. `PUSH_LOG: unavailable` comes with a `PUSH_LOG_CAUSE:` line: `no-redactor` when the github skill's redactor is missing or the redaction failed, `write-failed` when the file could not be written in the scratch directory.

**After the checks.** `ship_pr.py prepare` seeds the PR body with the repository's template and any [evidence rules](validate-pr-description.md#evidence-rules) in its contributor docs. The model writes the title and body from the diff and checks only met acceptance criteria. `ship_pr.py check` validates the body and paths against the trusted base validator. The model passes the title and every other value it substitutes to the shell in single quotes, so the shell expands nothing in them. When that validator cannot run, compare the paths to the diff by hand. A body path that is not in the diff comes out of the body before publish, and `--paths-checked-by-hand` is passed only when every body path is in the diff; the report names that by-hand check under `WARNINGS:`. The model reruns `check` at most 3 times, then reports `RESULT: BLOCKED`. A STOP ends that call: the model does only what the STOP's section says and reruns a stopped call at most once, and a second STOP ends the run as `RESULT: BLOCKED`. Security and tests count as clear only when both ran on HEAD and the model read their output. `ship_pr.py publish` rechecks the gates, pushes, and creates or reuses a PR. It does not commit. The model then runs `ship_preflight.py --check pipeline --pr <number>` against the PR. The report names the result and keeps a PR open when checks fail. A deferred check must settle before reporting `SHIPPED`. The skill ends at the PR and pipeline verdict; it never merges.

**References.** `stops.md` explains each STOP and its recovery. `required-checks.md` describes required GitHub checks. `review-marker-resolution.md` describes the validator and its exit codes.

**Scripts.** The skill directory holds the ADR-127 driver scripts: `ship_detect.py`, `ship_preflight.py`, and `ship_pr.py`, with these helper modules: `_ship_common.py` for the shared result protocol and run helpers, `_ship_paths.py` for the scratch-directory guards and the line-by-line mask of a saved log, `_ship_push_lock.py` for the push lock, `_ship_remote.py` for remote URL parsing, the line that states why a git call failed, and the credential patterns for a saved log, `_ship_repo.py` for the repository a URL names and the remote that holds a PR's target, `_ship_pr_query.py` for the open-PR query and for checking the branch names git accepts, both a PR's target and a typed `--base`, `_ship_pipeline.py` for the pipeline readers, `_ship_signals.py` for deferring cancellation signals while a child starts and keeping what a killed child printed, `_ship_windows.py` for the Windows program lookup, `_ship_pr_create.py` for the PR create on each host and the log of a failed push, and `ship_pr_checks.py` for the body checks. Each prints `KEY: value` lines and ends on one `NEXT:` or `STOP:` line, with exit codes 0 to 4. `ship_pr.py check` runs the base branch's copy of the paths-in-diff validator from a private temporary directory, never the copy on the branch being shipped. A PR that edits that validator is checked by the base version until it merges. On Windows, `ship_detect.py` stops with `unsafe-checkout` when the checkout root or the current directory holds a file such as `git.exe`, `gh.cmd`, or `az.bat`, because Windows would run it in place of the installed program. With an open PR, the base is that PR's own target branch, and a `--base` naming another branch stops with `base-mismatch`. `ship_pr.py publish` holds the shared per-branch push lock under `$HOME/src/scratch/locks/` for the whole push, and stops with `push-locked` when another push of the branch holds it. A host that cannot take the lock, such as Windows, pushes without it and prints `PUSH_LOCK: unavailable`. It also prints `PUSH_LOCK_CAUSE:` with the first step that failed: `no-flock`, `no-home`, `mkdir-failed`, `open-failed`, or `flock-failed`. The last three end with the errno name, as in `mkdir-failed EACCES`, or with `OSError` when the error has no name. The push stops if no time remains beyond the 120-second create reserve. No child call starts once the 540-second run budget expires. Off Windows the PR create runs in its own process group on GitHub and Azure DevOps. A create timeout, a Ctrl-C, or a SIGTERM, SIGHUP, or SIGQUIT triggers group cleanup. The group kill requires an unreaped create leader in its own group. Children that leave that group can outlive the create. Each of those ends on `STOP: pr-create-failed`, exit 3, with a note to rerun `publish`, which detects an open PR. In a checkout of this repository, the review marker validator and the checks helper are the branch's own copies (the skill directories are symlinks), unlike the paths validator, which runs from the base branch. Plugin installs run them from the install cache. `SKILL.md` calls these scripts for detection, preflight, preparation, checking, publishing, and pipeline discharge. Its stated call budget is 6 script calls for one clean owner pass and 2 for a clean contributor pass. `tests/skills/ship/test_ship_driver_budgets.py` checks both budgets and the ADR-127 byte budget.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`review`](review.md): writes the marker that check 3 validates.
- [`validate-pr-description`](validate-pr-description.md): checks PR metadata.
- [`pipeline-validator`](pipeline-validator.md): Azure DevOps only. `/ship` does not call it.
- Source: [`SKILL.md`](../../src/claude/skills/ship/SKILL.md)
- References: [`review-marker-resolution.md`](../../src/claude/skills/ship/references/review-marker-resolution.md), [`stops.md`](../../src/claude/skills/ship/references/stops.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
