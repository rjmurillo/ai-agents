# Fail-Open Inventory

Every place in this repository where a check can fail to prove its contract and
the run still reports success. One row per path.

Scope: local git hooks, `scripts/validation/`, `.github/workflows/`,
`.github/scripts/`, path-filtered job skips, and bypass markers.

## What this file records, and what it does not

This file records **observed behavior on a named ref**. Each row says what the
path does today: what makes it fail open, what the caller sees, and whether the
degradation is visible anywhere. Every row was read at the cited line, not
inferred from a name or a docstring.

Every row now carries a `Target`, an `Owner`, and an `Expiry`, filled in on
2026-09-29 under issue #5636. The observed-state columns describe the code as
read at the cited ref. The `Target` column is the policy call, made with the
rules below, and the four classes are defined in "Owner, expiry, and review
date". A row marked `C` is deliberately not decided here: it needs an owner
call, and the epic report lists the options.

Recording the current state first is what makes the policy call reviewable: the
argument for keeping a path advisory is much easier to weigh when the blast
radius of that choice is written down next to it.

## Column definitions

| Column | Meaning |
|---|---|
| `Path` | File and line where the fail-open branch lives. |
| `Trigger` | The condition that makes the check stop proving its contract. |
| `Caller sees` | The exit code, status, or state the caller actually observes. |
| `Class` | Observed today: `BLOCKING`, `ADVISORY`, `INFORMATIONAL`, or `RETIRED`. |
| `Visible` | Whether the degradation is surfaced: `yes`, `partial`, or `no`. |
| `Contract` | `TYPED` if the path reports through `scripts/validation/evidence.py` (or, for a self-contained skill script that cannot import it, through its parity-tested `TYPED_RESULT_VOCABULARY` mirror), `BOOLEAN` otherwise, `N/A` for a row whose construct no longer exists. A workflow or lefthook row is `TYPED` when its step or job hands its result to `scripts/ci/report_advisory_result.py`. |
| `Documented` | `DELIBERATE` when the code or a comment states the reason, `UNDOCUMENTED` otherwise. |
| `Target` | The policy call: `A` fail closed, `B` keep non-blocking, `C` owner call pending, or `RESOLVED`. |
| `Owner` | Who answers for the row. Defaults to the repository owner. |
| `Expiry` | The date the row is re-read, the PR that fixed it, or the date a `C` decision is due. |

`Class` is observed, not aspirational. A check is `BLOCKING` when its non-zero
exit actually stops a push or a merge today. A check wired into a workflow that
carries `continue-on-error: true` is `ADVISORY` no matter what its name
suggests, because nothing downstream reads its failure.

`Visible: partial` means the degradation appears somewhere a person could find
it (a log line, a job summary) but nothing machine-readable carries it, so no
gate and no dashboard can count it.

## How this inventory was produced

Enumerated against `main` at `16ed125` by four independent scans, one per
surface, each required to cite a line it had actually opened. The three
`ai-spec-review.yml` rows are the exception: they were read later, at the
commit their dated update names.

1. `.github/workflows/**` for `continue-on-error`, shell suppressions
   (`|| true`, `|| :`, `|| echo`, `2>/dev/null` on a check command, `set +e`),
   and steps whose failure is never re-asserted.
2. Path-filtered job skips, separating a filter that scopes a diff-scoped
   validator (legitimate) from one that hides a whole-tree validator behind a
   diff (the defect class `.claude/rules/ci-scripts.md` names as "Path filters
   gate the diff, never the tree").
3. `scripts/validation/**` and `.github/scripts/**` for guard clauses that
   return success because a dependency, ref, or file was absent, for
   exception handlers that swallow a check, and for soft-warn modes that
   default to non-blocking.
4. Bypass markers, environment variables, and CLI flags that disable or
   downgrade a check, recording whether the authorization is machine-verified
   or prose.

## Prior art this inventory does not re-litigate

Issue #2808 hardened four workflows against this same class:
`audit-hook-bypass.yml`, `pytest.yml` (security step, formerly bandit), `memory-validation.yml`,
and `drift-detection.yml`. Issue #5626 later deleted `memory-validation.yml`
outright as fully redundant, so three of the four remain live. `tests/workflows/test_workflow_fail_open_guards.py`
pins those contracts so the suppression cannot return without a test failing
first. Those four are listed below as `RETIRED` rows so a later reader does not
rediscover them as open findings.

## Bypass markers and escape hatches

Anything that disables or downgrades a check. `Authorization` records whether
the repository machine-verifies who may use it.

| Path | Mechanism | Disables | Who can set it | Authorization | Auditable | Target | Owner | Expiry |
|---|---|---|---|---|---|---|---|---|
| `.github/workflows/agent-drift-detection.yml` (bypass steps and job removed) | commit marker `[skip-drift-check]`, removed; divergences now live in `.agents/governance/drift-allowlist.json` | the `validate` job, the regenerate-vs-committed diff check | any contributor who can write a commit message on the PR | shape-verified: the validator requires an exact `path` and a non-empty `reason` per entry and exits 2 otherwise. Whether the divergence is justified is a reviewer call; CODEOWNERS requires the owner on the allowlist file, the loader, and the generator | yes, job summary plus commit history | RESOLVED, issue #5636, PR #6056: marker and unchecked-checklist path dropped; allowlist read by `build/generate_agents.py --validate` | n/a | n/a |
| `.github/workflows/agent-drift-detection.yml` (checklist boxes removed) | three unchecked `- [ ]` markdown boxes naming the marker's preconditions, removed with the marker | nothing; they were the stated preconditions for the row above | n/a | RESOLVED by removal: the workflow no longer contains a `- [ ]` box or the marker | n/a | RESOLVED, issue #5636, PR #6056: the marker and its checklist are gone, so no prose-only precondition remains | n/a | n/a |
| `lefthook.yml:102,108,114,128,139,151,159,178,377,385,398,408,418,426,443,451`, `checks_tooling.py:323`, `pre_pr.py:483`, `staged_markdown_lint.py:50`, `pre_pr_jobs.py:142`, `pre_pr_pool_stop.py:288`, `.github/actions/setup-code-env/action.yml:137-143` | `SKIP_AUTOFIX=1` | 14 pre-commit jobs that fix, generate, or stage files. Markdown and Python keep a check job (`python-check` is advisory). No CI workflow names the MCP config, memory cross-reference, or session episode jobs | anyone locally, plus a CI action input `skip-autofix` defaulting to `0` | allowlisted with an owner, reason, and expiry in `.agents/governance/bypass-allowlist.json`; `check_bypass_allowlist.py` fails on an unlisted use and on an expired entry. Limit: the variable is still unauthenticated at run time, so the entry records that the exception is owned, not who set it, an unauthenticated toggle | no, stdout only (`verify_code_env.py:122-123`) | B: keep bypass. It skips only jobs that fix, generate, or stage files, but not every one has a paired check. | rjmurillo | 2027-02-24 | <!-- citation-freshness: ignore -- multiple citations on one table row; the checker tests every anchor in the row against every cited range, so a correct citation fails on a sibling row's anchors. Each range here was read at main 994cec451 and verified individually. The `lefthook.yml` ranges moved with their jobs on 2027-01-02. -->
| `scripts/validation/git_hook_policy.py:7546-7553` | `SKIP_YAMLLINT=1` | the `yaml-advisory` job | anyone locally | allowlisted with an owner, reason, and expiry in `.agents/governance/bypass-allowlist.json`; `check_bypass_allowlist.py` fails on an unlisted use and on an expired entry. Limit: the variable is still unauthenticated at run time, so the entry records that the exception is owned, not who set it | partial, a stdout line and a typed `SKIP` line on stderr | B: keep bypass. Skips only the advisory yaml job. | rjmurillo | 2027-03-10 |
| `scripts/validation/git_hook_policy.py` (removed) | `SKIP_RETROSPECTIVE_GATE=true` | previously the `retrospective-policy` pre-push job | n/a | RESOLVED by removal: the gate demanded a retrospective per calendar day or per session, so the common case was a push blocked on a write nothing had asked for. Gate, flag, and handling are deleted; retrospectives are event-triggered (`/retrospective fill`, `retrospective` skill; the Post-PR Retrospective workflow was deleted on 2026-11-25) | n/a | RESOLVED | n/a | n/a |
| `scripts/detect_scope_explosion.py` (removed) | `SKIP_SCOPE_CHECK=1` | previously the `scope-policy` and `branch-scope` gates | n/a | RESOLVED by removal, ADR-100 item 4, issue #5241: item 3 demoted both gates to advisory first, then the flag and its handling were deleted, so there is nothing left to bypass | n/a | RESOLVED | n/a | n/a |
| `scripts/validation/check_push_lock_before_commit.py:45-56,71,79,128-131,145-146,159-175,179-181` | `SKIP_PUSH_LOCK_COMMIT_GUARD=1`. Without the toggle, the probe also allows the commit when git cannot name the branch or the lock directory cannot be resolved, and when the lock file cannot be opened or locked; then it prints that the lock is free | the `push-lock-commit-guard` pre-commit probe (issue #5123 race guard) | anyone locally | allowlisted with an owner, reason, and expiry in `.agents/governance/bypass-allowlist.json`; `check_bypass_allowlist.py` fails on an unlisted use and on an expired entry. Limit: the variable is still unauthenticated at run time, so the entry records that the exception is owned, not who set it | no, stdout only | B: keep bypass. Local race-guard probe; developer escape hatch, stdout only. | rjmurillo | 2027-02-24 |
| `scripts/validation/run_workflow_local_test.py:35-36,114,2594-2599,2759-2760`, `checks_plugin.py:349-420` | `SKIP_WORKFLOW_LOCAL_TEST=true` or `1` | the blocking `workflow-local-run` pre-push job and the pre-PR Workflow Local Run gate, with their actionlint stage, for every changed workflow | anyone locally | allowlisted with an owner, reason, and expiry in `.agents/governance/bypass-allowlist.json`; `check_bypass_allowlist.py` fails on an unlisted use and on an expired entry. Limit: the variable is still unauthenticated at run time, so the entry records that the exception is owned, not who set it | partial, one stdout line `workflow-local-test: BYPASSED`; nothing is stored, no typed line is printed, and `pre_pr.py` records the bypassed gate as `PASS` | B: keep bypass. Documented bypass for workflows that cannot run under act. The log is one stdout line, and the toggle works for any workflow. | rjmurillo | 2027-02-24 |
| `lefthook.yml:267-270` | `skip:` when `SKIP_ACTIONLINT=1` **or** `actionlint` is absent from PATH | the whole `actionlint` pre-commit job | anyone locally, and automatically on any machine without actionlint installed | allowlisted with an owner, reason, and expiry in `.agents/governance/bypass-allowlist.json`; `check_bypass_allowlist.py` fails on an unlisted use and on an expired entry. Limit: the variable is still unauthenticated at run time, so the entry records that the exception is owned, not who set it | no, `output: failure` hides the skip line of lefthook | B: keep bypass. Local pre-commit convenience when actionlint is absent; no workflow runs actionlint (`pr-validation.yml:196`). | rjmurillo | 2027-02-24 | <!-- citation-freshness: ignore -- the checker reads anchor names from the adjacent table rows, so this row is tested against a neighbor's names, and the row's own citation is correct -->
| `lefthook.yml:95-481`, 24 of 49 pre-commit jobs (2027-01-02) | lefthook's built-in `skip: - merge` tag | 24 pre-commit jobs on any commit lefthook classifies as a merge | anyone producing a merge commit, so not an opt-in flag at all | NONE, an unconditional structural skip | no, `output: failure` hides the skip line of lefthook | B: keep bypass. The merged content was gated on its source branches. An edit made in the merge itself was not, and these 24 jobs never see it. | rjmurillo | 2027-02-26 |
| `.claude/rules/universal.md` MUST NOT item 2 | `LEFTHOOK`, `LEFTHOOK_EXCLUDE`, `LEFTHOOK_BIN`, config override, direct hook edit, `--no-verify` | hook execution wholesale | anyone with local shell access | NONE by construction; these are lefthook's own variables and git's own flag, and no repo-side audit detects their use | no repo-side audit found | forbidden by rule already; enforcement surface B: keep bypass. Forbidden by rule already; `audit-hook-bypass.yml` is not a trail for these: `scripts/detect_hook_bypass.py` flags only a commit that changes `.agents/` or `.project-toolkit/` without a session log, or that adds a bash script under `.github/scripts/`. | rjmurillo | 2027-02-26 |

One decoy, recorded so a later reader does not mistake it for a hatch:
`git_hook_policy.py:8976-8981` reads `SKIP_CLI_E2E`, then rejects it, printing
`ERROR: SKIP_CLI_E2E=true cannot bypass a required CLI E2E gate` and exiting 2.
Setting it hardens the gate rather than skipping it.

## Local hook jobs that report success without proving their contract

Advisory by design in most cases. The column that matters is `Trigger`: several
of these return success not because they found nothing, but because they could
not run at all, and the two outcomes print differently only to a human reading
stdout. For a hook job, that human often sees nothing: `lefthook.yml:8-10` limits `output:` to `failure`, so a hook run in which every job passes prints no job output and no skip line. This also holds for the local hook rows of the bypass table above. `Visible: yes` means that the program prints the line, not that the person who runs git sees it.

The YAML job name is `yaml-advisory` (`scripts/validation/git_hook_policy.py:9198`).

Command-start handling: `_run_command` catches `OSError` at `scripts/validation/git_hook_policy.py:989-1027`, returning exit 3.
The old `except FileNotFoundError` never ran; a missing tool was reported as findings.

| Path | Function | Trigger | Caller sees | Class | Visible | Contract | Target | Owner | Expiry |
|---|---|---|---|---|---|---|---|---|---|
| `scripts/validation/git_hook_policy.py:7538-7574` | `run_yamllint` | yamllint findings, and separately a missing yamllint binary (see command-start handling above) | still `return 0`, and every non-pass path now prints one typed line on stderr (issue #5636): `SKIP` with `policy.env_bypass` for `SKIP_YAMLLINT=1`, `BLOCKED` with `tool.absent` for a missing yamllint or `timeout` for a kill, `FAIL` with `advisory.findings` for findings. Any other non-zero yamllint exit, a configuration error included, reads as findings too. Findings of warning level only (for example `line-length`, `truthy`, `comments`) make yamllint exit 0, so they print no typed line | ADVISORY | yes | TYPED | B: keep advisory. Advisory yaml lint; findings of warning level only are not typed. | rjmurillo | 2027-02-26 |
| `git_hook_policy.py` (removed) | `run_planning_advisory` | any exit code from the planning validator | RESOLVED by deletion, 2026-12-25: the validator, its hook jobs, and its workflow were deleted because no agent or skill writes the format it checked, so the construct cannot run | n/a | n/a | n/a | RESOLVED by deletion | n/a | n/a |
| `git_hook_policy.py:7628-7683` | `run_taste_advisory` | findings present; a scan crash still blocks | findings still `return 0`; typed reasons are defined at `scripts/validation/evidence.py:179-235`: findings print a typed `FAIL` line with `advisory.findings`; a crash still blocks with exit 2 and prints a typed `FAIL` line with `script.failed` (issue #5636) | ADVISORY | yes | TYPED | DELIBERATE, docstring says "Advisory covers findings, not failures" Classified B: keep advisory. Findings advisory, crash blocks. Already correct. | rjmurillo | 2027-03-12 |
| `git_hook_policy.py:8892-8926,9202` (`additions-advisory`) | `additions_advisory` | findings, and separately `git diff --numstat` itself failing | still always `return 0`; a failed `git diff --numstat` prints a typed `BLOCKED` line with `diff.failed` and more than 500 added lines prints a typed `FAIL` line with `advisory.findings` (issue #5636) | ADVISORY | yes | TYPED | B: keep advisory. Advisory measurement. | rjmurillo | 2027-03-12 |
| `git_hook_policy.py:9040-9077` | `bot_cascade_advisory` | `gh` binary absent, or no PR resolvable | still `return 0`; typed reasons are defined at `scripts/validation/evidence.py:179-241`, and typed lines on stderr (issue #5636): `BLOCKED` with `tool.absent` for a missing `gh` or `timeout` for a kill, `SKIP` with `pr.unresolved` for no PR and for any other non-zero or empty `gh pr view` result, an authentication failure included, `UNKNOWN` with `output.malformed` for unparseable output, `UNKNOWN` with `evidence.incomplete` for an incomplete thread fetch, `BLOCKED` with `lookup.failed` for a failed review query, `FAIL` with `advisory.findings` for unresolved threads or a fresh bot review | ADVISORY | yes | TYPED | B: keep advisory. Advisory; prints that it skipped. | rjmurillo | 2027-03-12 |
| `git_hook_policy.py:8818-8858` (`run_workflow_local`) | `run_workflow_local` | child exit code 4, "unrunnable locally, needs secrets absent from this environment" | child exit `4` is still converted to `0`, and now prints a typed `BLOCKED` line with `auth.unavailable`, so the job no longer reports PASS silently though `act` never executed the workflow (issue #5636). A missing tool in a managed environment (`run_workflow_local_test.py:2568-2574`) also returns 0; it prints `DEGRADED` and no typed line. Two more paths return 0 with no typed line: a push where only some workflows need absent secrets skips those and prints a note (`run_workflow_local_test.py:2742-2752`), and a push whose only workflow is `pytest.yml` gets `--no-full`, so only actionlint runs (`git_hook_policy.py:8838-8839`) | ADVISORY | yes | TYPED | DELIBERATE, the exit 4 contract is documented at `run_workflow_local_test.py:84-87` Classified B: keep advisory. Documented exit 4 contract; the `DEGRADED`, mixed-batch, and `--no-full` paths are not typed. | rjmurillo | 2027-02-26 | <!-- citation-freshness: ignore -- multiple citations on one table row; the checker tests every anchor in the row against every cited range. Each range was read on 2027-01-02. -->
| `lefthook.yml` (removed) (`worktree-gc-report`) | n/a | any non-zero exit of the script | RESOLVED by deletion, 2027-01-01: the pre-push job was removed (ADR-135) because the report cost 37 CPU seconds a push and never blocked one, so the construct cannot run. The script stays and an operator runs it on demand | n/a | n/a | n/a | RESOLVED by deletion | n/a | n/a |
| `lefthook.yml:121-128` (`python-autofix`) | n/a | any ruff violation | still exit 0, now through `scripts/ci/report_advisory_result.py run`: ruff exit 1 is a typed `FAIL` with `advisory.findings`, any other non-zero exit a typed `BLOCKED` with `script.failed`, so a ruff crash no longer reads as findings. `--propagate-errors` keeps a ruff crash failing the hook, as it did under `--exit-zero`. Also applied to the `python-check` pre-commit job | ADVISORY | yes | TYPED | B: keep advisory. Advisory ruff run; in `pytest.yml`, two ruff lint steps run as ratchets, which stop new violations, and the format check and the security rules step fail on any finding. | rjmurillo | 2027-03-12 | <!-- citation-freshness: ignore -- multiple citations on one table row; the checker tests every anchor in the row against every cited range, so a correct citation fails on a sibling row's anchors. Each range here was read at main 994cec451 and verified individually. The `lefthook.yml` ranges moved with their jobs on 2027-01-02. -->
| `lefthook.yml:294-300,561-565` plus `.claude/skills/review/scripts/detect_infrastructure.py:135-195` | n/a | any finding, including the CRITICAL branch | with `--require-security-review` (pre-push job): exit 1 on CRITICAL unless HEAD is a `/review` marker commit binding the security axis to its parent, exit 3 when git cannot answer. Pre-commit job and default invocation still exit 0 | BLOCKING at pre-push, ADVISORY at pre-commit and by default | yes, stderr names the missing marker; `--json` carries `security_review` with a typed `state` and `reason` | TYPED | RESOLVED, issue #5636, PR #6062: pre-push blocks a CRITICAL push without a SHA-bound marker; a new commit moves HEAD off the marker and invalidates it. Pre-commit stays advisory because no marker can bind a commit that does not exist yet. Limits, stated plainly: this is a local guardrail, not a control. The marker is an empty commit carrying a trailer, so anyone with commit rights can write it; `--no-verify` skips the hook; no CI job re-checks it; only HEAD's marker is read, so a push of another ref is judged by HEAD | n/a | n/a | <!-- citation-freshness: ignore -- multiple citations on one table row; the checker tests every anchor in the row against every cited range, so a correct citation fails on a sibling row's anchors. Each range here was read at main 16ed125 and verified individually. The `lefthook.yml` ranges moved on 2027-01-02 and were read again then. -->
| `.github/workflows/audit-hook-bypass.yml:46-75` plus `scripts/detect_hook_bypass.py:11-14` | n/a | commits that change `.agents/` or `.project-toolkit/` without a session log, or add a bash script under `.github/scripts/` | an indicator never blocks; a detector crash or a missing report fails the detection step. The "Report findings" step runs the detector again through `report_advisory_result.py run` | INFORMATIONAL | yes, uploads `hook-bypass-audit.json` and posts a `::warning::` | N/A | DELIBERATE, audit by design Classified B: keep advisory. The artifact is not a trail of hook bypasses: session log creation is discontinued, so the detector flags every non-merge commit that changes `.agents/` or `.project-toolkit/` and has no session log, with or without a bypass. | rjmurillo | 2027-02-26 | <!-- citation-freshness: ignore -- multiple citations on one table row; the checker tests every anchor in the row against every cited range, so a correct citation fails on a sibling row's anchors. Each range here was read at main 994cec451 and verified individually. -->

## Validators under `scripts/validation/` and `.github/scripts/`

`Contract` distinguishes a gate reporting through the typed states added in
#5641 from one still on the boolean contract. A TYPED row is not automatically
safe: two of them below reach `PASS` or a licensed `BLOCKED` with a real
finding or an absent tool underneath.

| Path | Function | Trigger | Caller sees | Class | Contract | Visible | Documented | Target | Owner | Expiry |
|---|---|---|---|---|---|---|---|---|---|---|
| `check_serena_memory_worktree_scope.py:351-375` | `validate_serena_memory_worktree_scope` | any finding, and separately `git worktree list` failing | returns a typed result (issue #5636): `FAIL` with reason `advisory.findings` for a finding, `BLOCKED` with `listing.failed` when `git worktree list` fails, `BLOCKED` with `entries.unreadable` for an unreadable sibling, else `PASS` naming the examined count. A sibling under a parent directory that cannot be read counts as a stale entry, and a mutation scratch worktree is not scanned; neither changes `PASS`. `pre_pr_policy` licenses each pair by name, so the push is not blocked | ADVISORY | TYPED | yes | DELIBERATE, the docstring states why the gate stays advisory | B: keep advisory. Advisory worktree hygiene report. | rjmurillo | 2027-02-26 |
| `check_tmp_worktrees.py:406-444` | `validate_tmp_worktrees` | any finding, and separately `git worktree list` failing | returns a typed result (issue #5636): `FAIL` with `advisory.findings` for a worktree or low free space, `BLOCKED` with `listing.failed` or `entries.unreadable` (an unreadable entry, `.git` marker, or free-space reading; a directory another user owns whose `.git` marker cannot be read is counted as foreign and disclosed, not unreadable), `SKIP` with `tree.absent` when the temp root is absent, else `PASS`. `pre_pr_policy` licenses the `FAIL` and `BLOCKED` pairs by name and every `SKIP` through its `*` exception, so the push is not blocked | ADVISORY | TYPED | yes | DELIBERATE | B: keep advisory. Advisory worktree hygiene report. | rjmurillo | 2027-03-19 |
| `check_in_root_worktrees.py:333-356` | `validate_in_root_worktrees` | any finding, and separately `git worktree list` failing | returns a typed result (issue #5636): `FAIL` with `advisory.findings` for an in-root worktree, `BLOCKED` with `listing.failed` or `entries.unreadable` (an unreadable entry or `.git` marker), else `PASS`. `pre_pr_policy` licenses each non-`PASS` pair by name, so the push is not blocked | ADVISORY | TYPED | yes | DELIBERATE, the docstring states why the gate stays advisory | B: keep advisory. Advisory worktree hygiene report. | rjmurillo | 2027-03-19 |
| `checks_citations.py:234-278` | `validate_spec_contradiction` | any subprocess exit code, including the script being missing | returns a typed result (issue #5636): `FAIL` with `advisory.findings` and the finding count when the script reports a contradiction at exit 0, `BLOCKED` with `script.failed` for any non-zero exit, `BLOCKED` with `output.malformed` for an unreadable report, `SKIP` with `script.absent` when the script is missing, `SKIP` with the producer's reason (`pr.unresolved`, `base_ref.unresolved`, `scope.empty`) when it printed `[SKIP]` because nothing was compared, else `PASS`. A linked issue that cannot be fetched is not compared and does not change the state, and a failed `git diff` reads as `scope.empty` (`spec_contradiction.py:335-336,398-406`). `pre_pr_policy` licenses the `FAIL` and `BLOCKED` pairs by name and every `SKIP` through its `*` exception, so the push is not blocked | ADVISORY | TYPED | yes | DELIBERATE, the docstring keeps the heuristic advisory | B: keep advisory. Advisory contradiction heuristic. | rjmurillo | 2027-02-26 |
| `active_plan_closeout.py:260-319` | `validate_active_plan_closeout` | any closeable-plan warning | returns a typed result (issue #5636): `FAIL` with `advisory.findings` for a closeable plan, `BLOCKED` with `lookup.failed` when a `gh` lookup returns no usable state, else `PASS` naming the lookup count. Each non-`PASS` pair is licensed by name | ADVISORY | TYPED | yes | DELIBERATE | B: keep advisory. Advisory closeout warning. | rjmurillo | 2027-03-19 |
| `checks_dash.py` | `validate_dash_prohibition` | base ref unresolved, or `git diff` fails | returns a typed result (issue #5636): a scan that cannot run is `FAIL` under CI (blocks, reason `base_ref.unresolved` or `diff.failed`) and `SKIP` locally with the same reason and a warning; a violation is `FAIL` with `violations.found` and the hit count; blobs git cannot read make it `BLOCKED` with `entries.unreadable`, licensed by name so the gate does not start blocking (decision D10); a clean scan is `PASS` naming the examined count. `FAIL` rather than `BLOCKED` under CI keeps the pre-PR exit code at 1 | BLOCKING under CI on failure-to-run, ADVISORY locally | TYPED | yes | DELIBERATE, local warning kept on purpose | RESOLVED, issue #5636, PR #6057: fails closed under CI, warns locally; the failed `git diff` branch takes the same path | n/a | n/a |
| `checks_dash.py:175-218` | `_find_dash_violations` | `git show HEAD:<path>` non-zero for one changed file | RESOLVED, issue #5636: the file is still dropped from the scan (unchanged decision, ADVISORY on the narrowing itself), but each skipped file now prints one typed line, `[BLOCKED] validate_dash_prohibition reason=entries.unreadable ... detail=...`, built by `_find_dash_violations` through `CheckOutcome`, and a clean run's summary line distinguishes examined count from candidate count, e.g. `1 of 2 file(s) checked; 1 unreadable at HEAD, skipped` | BLOCKING gate, narrowed scope (unchanged); the narrowing is now visible | TYPED | yes, both the run-time print and stdout | DELIBERATE, source comment and printed warning agree | RESOLVED, issue #5636 (see Caller sees) | n/a | n/a |
| `check_canonical_citations.py` | `main` | violations found with `STRICT_CANONICAL_CHECK` unset, the default | exit 0 despite violations, unchanged. A separate count ratchet fails when the `STRICT_CANONICAL_CHECK=1` count rises above the baseline of 3 | ADVISORY per run, BLOCKING on growth via the ratchet | TYPED | yes, one typed line on stderr per non-pass path: `FAIL` with `advisory.findings` (soft warning) or `violations.found` (strict), `SKIP` with `tree.absent` (no scan roots); stdout and exit codes unchanged | DELIBERATE, "Failure mode by default: WARNING (exit 0)" | A: hardened by owner decision D24 (issue #5636, "Ratchet is the gate"). The D11 count ratchet, PR #6058 (`scripts/ci/canonical_citations_count_ratchet.py`), blocks any increase in the violation count. It compares the aggregate, so a removed claim can offset an added one in the same change. Existing violations stay until the ratchet count is lowered. | rjmurillo | fixed in #6058 |
| `checks_citations.py:142-181` | `validate_canonical_citations` | soft-warn mode, per the row above | returns a typed result (issue #5636): `FAIL` with `advisory.findings` and the count when the soft-warn report has findings at exit 0 (licensed, so unchanged non-blocking), `FAIL` with `violations.found` on exit 1 (strict mode) or `script.failed` on any other non-zero exit, both blocking as before, `SKIP` with `script.absent` or `tree.absent`, `BLOCKED` with `output.malformed` for an unreadable report, else `PASS` | ADVISORY | TYPED | yes | DELIBERATE | A: hardened by owner decision D24 (issue #5636, "Ratchet is the gate"). The D11 count ratchet, PR #6058 (`scripts/ci/canonical_citations_count_ratchet.py`), blocks any increase in the violation count. It compares the aggregate, so a removed claim can offset an added one in the same change. Existing violations stay until the ratchet count is lowered. | rjmurillo | fixed in #6058 |
| `checks_citations.py:184-231` | `validate_orchestrator_citations` | `check_orchestrator_citations.py` absent | returns a typed result (issue #5636): `FAIL` with `script.absent` when the validator is missing and `FAIL` with `violations.found` (exit 1), `script.failed` (any other exit), or a timeout or signal reason, all unlicensed so all block as before, else `PASS` | ADVISORY | TYPED | yes | DELIBERATE | A: fail closed. Fixed in #6044. | rjmurillo | fixed in #6044 |
| `checks_copilot.py:32-72` | `validate_copilot_routing_exclusions` | `FileNotFoundError` raised while scanning a shipped skill file (a missing copilot-cli template raises `RoutingConfigError` instead, which already fails) | returns a typed result (issue #5636): `SKIP` with `tree.absent` when a skill file the scan reads is not found (still non-blocking; it names the path the OS reported), `FAIL` with `violations.found` for a violation and `FAIL` with `validator.raised` for any other raise, including a missing template (both block as before), else `PASS` | ADVISORY | TYPED | yes | DELIBERATE | B: keep advisory. The FileNotFoundError branch is dead code for a missing template: that case raises RoutingConfigError, which the broad handler already turns into a failure. An absent skills tree or empty exclusion set still passes with nothing scanned; recorded, not decided. | rjmurillo | 2027-02-26 |
| `checks_coverage.py:72-157` | `validate_review_marker` | `REVIEW_MARKER_ENFORCED` unset (default) and either the script is missing or the marker check fails | returns a typed result (issue #5636): `PASS` naming `HEAD` for a valid marker; advisory mode returns `SKIP` with `policy.exempt` when HEAD carries no `Reviewed-By` trailer, `FAIL` with `advisory.findings` for any non-zero exit on a HEAD that carries one (licensed), and `SKIP` with `script.absent`; `REVIEW_MARKER_ENFORCED` returns unlicensed `FAIL` with `violations.found` or `script.absent`, so it blocks | ADVISORY | TYPED | yes | DELIBERATE, escalate with `REVIEW_MARKER_ENFORCED=1` | B: keep advisory. Escalates with REVIEW_MARKER_ENFORCED=1. No trailer on HEAD is a policy-exempt SKIP, including a reviewed branch with new commits on top; with a trailer on HEAD, any non-zero exit of the script warns, a timeout or a configuration error included. | rjmurillo | 2027-03-19 |
| `check_git_hook_health.py:409-427`, via `:486` <!-- citation-freshness: ignore -- the second line is the validate_git_hook_health call into _evaluate; the checker takes anchors from the whole row, which names other code --> | `_evaluate` | `GITHUB_ACTIONS` or `CI` is set | `return 0`, 0 hooks probed, now with a typed `SKIP` line on stdout: `policy.exempt` under CI, `tree.absent` for no lefthook config or no git repository. Through `pre_pr.py` each of the three is recorded as `PASS`, because `validate_git_hook_health` returns only true or false | ADVISORY under CI | TYPED | yes | DELIBERATE, and worth a second look: the check exists to catch an inert pre-push hook and disables itself in the one environment that could report it centrally | B: keep advisory. Local hooks do not exist in CI, so a CI skip is a not-applicable skip. | rjmurillo | 2027-02-26 |
| `checks_tooling.py:646-758` | `validate_yaml_style` | yamllint exits non-zero with real style violations | `FAIL` with `advisory.findings` and the count of located findings on stdout (issue #5636), licensed for this validator by `pre_pr_policy`, so the gate does not block. A non-zero exit that printed no finding (a yamllint configuration error) is `BLOCKED` with `script.failed`, also licensed. An absent yamllint is `BLOCKED` with `tool.absent`, also licensed. A killed or timed-out yamllint is `UNKNOWN` and blocks. Findings used to read `PASS` with the exit code in `detail`. They still read `PASS`, and are not printed, when all are warning level, because yamllint then exits 0; `.yamllint.yml` sets `line-length` and `trailing-spaces` to warning | ADVISORY | TYPED | yes | DELIBERATE, "findings warn, never fail" | B: keep advisory. Findings warn by design; state is TYPED, except for findings of warning level only. | rjmurillo | 2027-02-26 |
| `evidence.py:830-896` | `default_pre_pr_policy` exceptions | `validate_workflow_yaml` or `validate_yaml_style` returns BLOCKED because actionlint or yamllint is absent; the third exception, `*`, licenses every `SKIP`. The advisory licences that `pre_pr_policy` adds are not part of this row | the state is recorded and printed, then the policy licenses it and the aggregate stays non-blocking | ADVISORY by policy | TYPED | yes | DELIBERATE, each carries a named justification | B: keep advisory. Each license carries a named justification. | rjmurillo | 2027-03-19 |
| `git_hook_policy.py:2335-2425` | `check_branch_context` | seven distinct conditions: merge in progress, no sessions dir, branch undetermined, no session log, no readable branch field, newest session log already upstream, linked-worktree session log path present at HEAD | still `return 0` at every fail-open site, and each now prints one typed `SKIP` line on stderr naming its reason (`git.merge_in_progress`, `tree.absent`, `branch.undetermined`, `evidence.incomplete`, or `policy.exempt`; `policy.exempt` covers the upstream-history and linked-worktree exemptions); the swallowed-exception handler prints a typed `UNKNOWN` line with `validator.raised` and the exception in a `detail=` field (issue #5636) | ADVISORY | TYPED | yes | DELIBERATE, "deliberately fail-open on every ambiguous input" | B: keep advisory. Deliberate on ambiguous input; each skip or unknown prints a typed line. | rjmurillo | 2027-03-19 |
| `active_plan_closeout.py:150-203` | `gh_issue_state` | invalid repository name, `gh` missing, timeout, OSError, non-zero exit, or unparseable state | still returns `None` on a failed lookup, but `validate_active_plan_closeout` now counts those and reports `BLOCKED` with reason `lookup.failed` (or `FAIL`, with the failed lookups in its detail, when another plan is closeable), so "unknown" and "genuinely open" no longer read alike downstream (issue #5636) | ADVISORY | TYPED | yes at the gate: `validate_active_plan_closeout` reports `BLOCKED` with `lookup.failed`. The function still returns `None`, and each failed lookup prints one typed line naming `tool.absent`, `timeout`, `lookup.failed`, or `output.malformed` | DELIBERATE per call, the conflation itself UNDOCUMENTED | B: keep advisory. Advisory lookup. | rjmurillo | 2027-03-19 |
| `.github/scripts/validate_investigation_claims.py:352-387` | `_run_diff_validation` | any violation count, and separately `git diff` itself failing | `return 0` closes the function. A failed `git diff` logs a warning and counts as 0 violations | ADVISORY | N/A | no in CI: the one workflow that runs this script passes `--mode session`, so this function does not run there | DELIBERATE, "advisory, always 0" | B: keep advisory. No workflow runs this mode, so it can be removed. | rjmurillo | 2027-02-12 |
| `.github/scripts/check_spec_failures.py` | `main` | RESOLVED by deletion, issue #6182: the script no longer exists | `Validate Spec Coverage` now takes its verdict from `scripts/ci/spec_coverage_verdict.py`, which needs no secret. The model review in `ai-spec-review.yml` was advisory and never failed the job; that workflow was deleted on 2026-11-25, so no model review runs and no infrastructure flag can turn a check red | n/a | N/A | yes, an `INFRA_FAILURE` label in the review comment (`generate_spec_report.py`) | was RESOLVED, issue #5738 and #6043 | RESOLVED by deletion, issue #6182 | n/a | n/a |
| `.github/scripts/check_design_review_gate.py:217-241,108-110,183-189,137-166`, `scripts/design_review_fields.py` | `run_gate` | no `DESIGN-REVIEW-*.md` files exist, and separately a file whose verdict the gate does not recognize: none, or a word that is in no verdict list, such as a misspelled verdict. A third case follows ADR-051: `NEEDS_CHANGES` or `BLOCKED` without a `P0` or `P1` priority, and `FAIL` or `REJECTED` at any priority | "Gate passes", `return 0`; an unrecognized verdict prints `[OK]` and passes. The ADR-051 case prints `[ADVISORY]` with the reason and passes. A priority that the gate cannot read counts as `P0`. If it cannot read the status, a `FAIL` or `REJECTED` that it finds counts as `BLOCKED`. Each review that this lets through gets a second look, which reads any YAML spelling, so `!!str BLOCKED` at `P1` blocks. There, a status that the gate still cannot read counts as `BLOCKED`, and a priority that is not one plain word counts as `P0`. If the frontmatter does not load as a YAML mapping, a `BLOCKED` or `NEEDS_CHANGES` anywhere in it can count, unless the status and each key are plain. A closed pair of YAML quotes and a trailing comment do not hide a verdict. 3 of the 11 review files said `"NEEDS_CHANGES"` in quotes (counted at `91968a9fd` on 2027-01-01) and passed until the gate read quoted values | INFORMATIONAL | N/A | yes | borderline for the empty scope only, which is not a fail-open; the pass for an unrecognized verdict is UNDOCUMENTED; the advisory pass is DELIBERATE, ADR-051 "CI Gate Logic" | B: keep advisory. The empty scope is not a fail-open. The pass for an unrecognized verdict is one: a misspelled blocking verdict does not block. That part does not fit class B, and the owner decides its class. | rjmurillo | 2027-02-26 |
| `subprocess_runner.py:369-386` | `_run_in_group` | `AssignProcessToJobObject` fails with `_ERROR_ACCESS_DENIED`, for example for a Windows child inside a job that forbids nesting; the error does not name its cause | the child still runs through `_resume_windows_process` and its own exit code stands, so no verdict is weakened. Only cleanup degrades: a timeout kills the direct child, not its descendants (the issue #6412 class). One warning line on this process's stderr names the downgrade; the returned stderr is unchanged | ADVISORY | BOOLEAN | partial, a stderr line only | DELIBERATE, the code comment says that it keeps the cleanup contract from before the job object | B: keep non-blocking. Refusing to run would block every validator in such a job. | rjmurillo | 2027-03-19 |
| `base_fetch_lock.py:117-143` | `one_fetch_at_a_time` | the clone's fetch lock is not held: the lock file cannot be opened or locked, or another fetch holds it for `WAIT_SECONDS` (30 s), which one live holder does when its refresh times out and it retries (`base_refresh.REFRESH_TIMEOUTS_SECONDS`, 15 s then 45 s, inside the lock at `checks_common._refresh_remote_base`); also a gate worker that got no state from the caller sets no lock (`pre_pr_pool._computed`). A serial run after setup, and a host without `fcntl`, take no lock and print no line | the `git fetch` still runs and its own exit code stands. Only the order degrades: when the remote moved, two fetches with no lock can both try to move `refs/remotes/origin/<branch>`, and git ends one with `cannot lock ref`. `_refresh_remote_base` returns that error to its caller, which applies its rule for any failed fetch, as it did before the lock existed: the CI parity gates and the count ratchets fail, and the build-script gates, `nl_debt_ceiling` and `check_adr_lifecycle` go on with the local ref, which can be the ref from before the other fetch moved it. One `NOTE:` line on stderr names the reason for a fetch without the lock: `base_fetch_lock` prints it for the first two cases, and `pre_pr_pool._computed` for a worker with no state ("its fetches take no fetch lock") | ADVISORY | BOOLEAN | partial, a stderr line only | DELIBERATE, the module docstring says the lock is an aid, never a condition | B: keep non-blocking. A holder that stopped must not hold every push of the clone. The wait stays under one holder's retry on purpose: a wait that covered it (about 70 s) would let three waits in turn use up the 210 s base of the pool deadline (`pre_pr_pool_deadline.POOL_SECONDS`). When that base runs out while a gate has no result, in the hook on a host, it grows once with the 1-minute load per CPU, to at most 420 s; a pooled run started directly, in CI or in a detected container keeps 210 s. | rjmurillo | 2027-03-19 |

### Coverage limit on this section

This section is a **lower bound, not a closed set**. `git_hook_policy.py` is
8,454 lines and `check_skill_md_portability.py` 1,464, both measured at
`16ed125`; each was sampled by targeted grep and context reads, not read end to
end. `scripts/validation/` holds 125 Python files, and those the grep passes did
not hit were not opened. `check_branch_context` alone holds several fail-open sites in one
function, which is the reason to expect more in the unread regions.

Do not read the absence of a path from this table as evidence that the path is
clean. `.claude/rules/universal.md` MUST NOT item 9 forbids asserting an
absence from a partial search, and this search was partial by construction.

## GitHub Actions workflows

25 constructs across `.github/workflows/*.yml`. There are no `.yaml` files, and
`2>/dev/null` returns zero matches repo-wide.

Every `continue-on-error` below has an entry in `.agents/governance/bypass-allowlist.json` (owner, reason, expiry), and `check_bypass_allowlist.py` fails on one that does not.

Grouped by how much the swallow actually costs. A `continue-on-error` whose
outcome a later step re-asserts is a different animal from one nothing reads.

### Group 1: swallowed, never re-asserted, no reason recorded

The rows to look at first. Nothing downstream reads the outcome and no comment
says why.

| Path | Workflow | Job.step | Construct | What fails silently | Visible | Contract | Target | Owner | Expiry |
|---|---|---|---|---|---|---|---|---|---|
| `skill-passive-compliance.yml:90` | Skill/Passive Context Compliance | `validate-compliance` / Run skill description budget | `continue-on-error: true` | a budget overrun or a script crash never fails the job, and no step reads the outcome | no | N/A | RESOLVED: no continue-on-error in this workflow on main b0e96997f | n/a | n/a |
| `ai-spec-review.yml` (deleted) | Spec Review (Advisory) | `review-spec` / Post PR Comment | `continue-on-error: true`, removed | RESOLVED by deletion, 2026-11-25: the workflow was deleted with its agent-* environment job, so the construct cannot run | n/a | N/A | RESOLVED, workflow deleted | n/a | n/a |
| `drift-detection.yml:47` | Agent Drift Detection | `detect-drift` / Emit K2 kill-criteria event | `continue-on-error: true` | kill-criteria metrics emission failure | yes, typed line for `drift-k2-event` | TYPED | B: keep advisory. Telemetry emission. | rjmurillo | 2027-03-24 |
| `drift-detection.yml:95` | Agent Drift Detection | `detect-drift` / Upload kill-criteria events | `continue-on-error: true` | the drift-events artifact upload failing. A missing events file also uploads nothing, and that reads as `PASS` | yes, typed line for `drift-events-upload` | TYPED | B: keep advisory. Artifact upload. | rjmurillo | 2027-03-24 |
| `agent-drift-detection.yml` (bypass marker step, removed) | Agent Drift Detection (CI) | `check-paths` / Check for bypass marker | `grep -c ... \|\| true`, removed | RESOLVED, issue #5636, PR #6056: the marker step and its `grep` are gone, so the construct cannot run | n/a | N/A | RESOLVED, PR #6056 | n/a | n/a |

### Group 2: on a workflow that gates a required PR check

| Path | Job.step | Construct | What fails silently | Visible | Contract | Documented | Target | Owner | Expiry |
|---|---|---|---|---|---|---|---|---|---|
| `memory-health.yml:97` | `health-check` / Run health check (Markdown) | `continue-on-error: true` | a `memory_enhancement` crash on the markdown path, or exit 1 for stale or broken citations, which gets the same typed line. Unlike the JSON path below, nothing re-asserts it: the only consumer is the PR-comment step, which posts `health-report.md` as it is. The shell creates that file before the command runs, so a crash posts an empty or partial report | yes, typed line for `memory-health-markdown` | TYPED | UNDOCUMENTED | B: keep advisory. Markdown report only; the JSON path is re-asserted. | rjmurillo | 2027-03-24 |
| `pr-validation.yml:144` | `validate-pr` / Post PR Comment | `continue-on-error: true` | the validation report failing to post. A missing `pr-validation-report.md` also posts nothing, and that reads as `PASS` | yes, typed line for `pr-validation-comment` | TYPED | UNDOCUMENTED | B: keep advisory. Comment posting only, behind a retry wrapper. | rjmurillo | 2027-03-24 |
| `ai-spec-review.yml` (deleted) | `review-spec` / Requirements Traceability Check | `continue-on-error: true`, removed | RESOLVED by deletion, 2026-11-25: the workflow was deleted with its agent-* environment job, so the construct cannot run | n/a | N/A | n/a | RESOLVED, workflow deleted | n/a | n/a |
| `ai-spec-review.yml` (deleted) | `review-spec` / Completeness Check | `continue-on-error: true`, removed | RESOLVED by deletion, 2026-11-25: the workflow was deleted with its agent-* environment job, so the construct cannot run | n/a | N/A | n/a | RESOLVED, workflow deleted | n/a | n/a |
| `memory-validation.yml:133` | `validate-memories` / Generate health report | `\|\| true` | RESOLVED by deletion, issue #5626: the workflow no longer exists, so the construct cannot run | n/a | N/A | was DELIBERATE, and the stated guard covered the JSON at :123, not this markdown file | RESOLVED by deletion, issue #5626 | n/a | n/a |
| `memory-validation.yml:112` | `validate-memories` / Verify all memories | `set +e`, rc captured and tolerated | RESOLVED by deletion, issue #5626 | n/a | N/A | was DELIBERATE | RESOLVED by deletion, issue #5626 | n/a | n/a |
| `audit-hook-bypass.yml:71-75` | `detect-bypass` / Report findings | `report_advisory_result.py run` without `--propagate-errors` | a second, redundant detector invocation swallows its own exit code, including the `>=2` crash contract | yes, typed line for `hook-bypass-report`: `FAIL` with `advisory.findings` on exit 1, `BLOCKED` with `script.failed` on a crash | TYPED | DELIBERATE, the workflow comment covers exit 1 and a crash | B: keep advisory. Redundant second invocation; the hardened detection step already failed on a crash. The step can be removed. | rjmurillo | 2027-02-12 |

### Group 3: scheduled or async workflows, not required checks

| Path | Job.step | What fails silently | Visible | Contract | Documented | Target | Owner | Expiry |
|---|---|---|---|---|---|---|---|---|
| `drift-detection.yml:73` | `detect-drift` / Summarize kill-criteria drift telemetry | the report exits 1 when a criterion fired, 2 on a configuration error, 3 on a metrics file that cannot be read, or crashes | yes, typed `FAIL` with `advisory.findings` for `drift-telemetry-summary` for every one of these exits, so a broken report reads as an alert | TYPED | DELIBERATE | B: keep advisory. Meant as an alert on exit 1, but it cannot fire here: the events file is git-ignored and holds only this run, a run records at most one K2 event, and K2 fires at 3. | rjmurillo | 2027-02-24 |
| `post-pr-retrospective.yml` (deleted) | `retrospective` / Run retrospective via Claude Code | RESOLVED by deletion, 2026-11-25: the workflow was deleted with its agent-* environment job, so the construct cannot run | n/a | N/A | n/a | RESOLVED, workflow deleted | n/a | n/a |
| `pr-maintenance.yml` | `discover-prs` / Detect orphan commits | RESOLVED by removal, 2026-12-15 (UTC): the step no longer carries `continue-on-error: true`. `report_advisory_result.py run` exits 0 for findings and for a detector crash, so the step still never blocks the sweep. A reporter that cannot start now fails the job, which the flag hid | yes, typed line for `orphan-commit-report`: `FAIL` with `advisory.findings` on exit 1, `BLOCKED` on a crash | TYPED | was DELIBERATE, Issue #4316, "Warn, never block" | RESOLVED, flag removed | n/a | n/a |
| `pr-validation.yml` | `validate-pr` / Check PR commit count | RESOLVED by deletion, ADR-100, issue #5241: the step no longer exists, so the construct cannot run | n/a | N/A | was DELIBERATE, issues #3262 and #5233 | RESOLVED by deletion, ADR-100 | n/a | n/a |
| `pr-validation.yml` | `validate-pr` / Apply needs-split label | RESOLVED by deletion, ADR-100, issue #5241: the step no longer exists, so the construct cannot run | n/a | N/A | was DELIBERATE, Issue #2557 | RESOLVED by deletion, ADR-100 | n/a | n/a |
| `pr-validation.yml` | `validate-pr` / Remove needs-split label | RESOLVED by deletion, ADR-100, issue #5241: the step no longer exists, so the construct cannot run | n/a | N/A | was DELIBERATE, Issue #2557 | RESOLVED by deletion, ADR-100 | n/a | n/a |
| `ai-spec-validation.yml:193` | `validate-spec` / External-signal gate (observe) | `continue-on-error: true` | RESOLVED by deletion, issue #6182: the step no longer exists, so the construct cannot run | n/a | N/A | was DELIBERATE, observe-only | RESOLVED by deletion, issue #6182 | n/a | n/a |

### Group 4: swallowed at step level, re-asserted by an explicit downstream gate

Lowest risk. Recorded because the construct is present and a later edit could
remove the re-assertion without touching the `continue-on-error` line.

| Path | Job.step | Re-asserted by | Target | Owner | Expiry |
|---|---|---|---|---|---|
| `agent-drift-detection.yml:125` | `validate` / Regenerate and validate agent files | "Fail when any drift check fails" reads `steps.validate.outcome` and exits 1 | B: keep blocking via downstream gate. Re-asserted by the downstream gate. | rjmurillo | 2027-03-24 |
| `agent-drift-detection.yml:137` | `validate` / Check plugin lib mirrors are in sync | same step | B: keep blocking via downstream gate. Re-asserted by the downstream gate. | rjmurillo | 2027-03-24 |
| `agent-drift-detection.yml:143` | `validate` / Check plugin manifest parity and description counts | same step | B: keep blocking via downstream gate. Re-asserted by the downstream gate. | rjmurillo | 2027-03-24 |
| `semantic-pr-title-check.yml:47` | `main` / `amannn/action-semantic-pull-request` | "Classify outcome (ignore Unicorn HTML flake, block real failures)" | B: keep blocking via downstream gate. Re-asserted by the classify step. An action failure with no `error_message` still passes; the classify step then prints a `PR title not checked` warning annotation, and the promotion evidence records `PASS` for that title. | rjmurillo | 2027-02-24 |
| `memory-health.yml:91` | `health-check` / Run health check (JSON) | "Parse health results" runs `parse_memory_health_results.py` with no `continue-on-error`; that script returns 1 on a missing, empty, unparseable, or schema-invalid report, so a crashed health command fails the job. Exit 1 for stale or broken citations is not re-asserted; it ends as a warning | B: keep blocking via downstream gate. Re-asserted by the parse step. | rjmurillo | 2027-03-24 |
| `software-engineering-library-activation.yml` (deleted) | `activation-gate` / Run live activation eval | job removed | RESOLVED by deletion, 2026-11-25: the workflow was deleted with its agent-* environment job | n/a | n/a |

### Excluded after reading

Not fail-open, recorded so the next scan does not re-triage them:
`test-codeql-integration.yml:101,139`; the `memory-validation.yml` `set +e`
pairs that ended in an explicit `exit $rc`, now moot since issue #5626 deleted
that workflow; `pytest.yml:600`, which is a comment about a historical or
avoided pattern rather than a live construct; and `if: always()` artifact
uploads plus the deliberate no-op skip jobs in `codeql-analysis.yml` and
`pr-maintenance.yml`. 2026-09-11: the `auto-assign-reviewer.yml:64` entry
above was retired; that workflow was deleted as a dead compatibility shell
for the disabled `rjmurillo-bot.yml` (epic #5456 cohort 3).

### Scope limit on this section

Findings on the `Visible` column are bounded by what the workflow YAML and step
outputs show. Python internals invoked from a `run:` step were read only where
they appear in the validator section above. Where a script's behavior on empty
or malformed input would move a `partial` to `yes` or `no`, that is unresolved.

## Path-filtered job skips

The defect class `.claude/rules/ci-scripts.md` names: "Path filters gate the
diff, never the tree." A filter is legitimate when the gated command only
inspects the changed files, or when the filter's glob covers the validator's
whole input domain. It is a defect when a whole-tree validator sits behind a
diff filter, because a pre-existing violation then goes unreported while the
check still reports success.

Triage snapshot taken before issue #5114: 30 candidates, 24
`dorny/paths-filter` workflows and 6 with a top-level `on: paths:` trigger.
Each verdict was decided by reading the called Python module, not the
workflow YAML alone. 6 defects, 24 legitimate, 0 unclear. After #5114,
`validate-adr-number-uniqueness.yml` carries no filter, so it left the
legitimate list; the tallies are historical, not current.

### Defects

| Path | Gated job | Command | Why it is a defect | Target | Owner | Expiry |
|---|---|---|---|---|---|---|
| `codeql-analysis.yml` | `analyze` | `github/codeql-action/analyze` | CodeQL scans the whole tree per language, so a plain push or PR that misses the `scannable` filter skips it. The PR filter stays. `merge_group` already forced a full run; a nightly `schedule` (cron `23 5 * * *`, was weekly) now bounds a missed run to one day | RESOLVED, issue #5636, PR #6059: nightly schedule added, PR filter kept, merge_group run already forced | n/a | n/a |
| `pytest.yml` (`count-ratchet-guard` job, `test` job ratchet steps) | `test` | `ruff_count_ratchet.py`, `subprocess_encoding_count_ratchet.py` | both ratchets scan git-tracked files repo-wide. PR #6036 already removed the job-level gate from `test`, so the steps ran on every PR at the time of this change; the new unfiltered `count-ratchet-guard` job runs them in a job of their own | RESOLVED, issue #5636, PR #6060 (step 1: job added, old steps kept) and the step 2 PR (job name pinned in `REQUIRED_CONTEXTS`, duplicate steps deleted from `test`). Owner step left: add the same context to ruleset 11104075 | n/a | n/a |
| `agent-drift-detection.yml:79` | `validate` | `build/generate_agents.py --validate` | the filter is a strict subset of the audited filter that `validate-generated-agents.yml` uses for the identical command. Missing `docs/agent-catalog.md`, `.claude/**`, `.github/agents/**`, `.github/instructions/**`, `.github/prompts/**`, and `.github/workflows/**`, so a change to only those triggers the sibling workflow and not this one | A: widen the filter. Fixed in #6042. | rjmurillo | fixed in #6042 |
| `memory-health.yml` | `health-check` | `memory_enhancement health`, whole `.serena/memories/` tree then `verify_all_citations` | citations point at arbitrary target files anywhere in the repository. A change to a cited target outside `.serena/memories/**` and outside `scripts/**/*.py` does not trip the filter, so a citation staled by that change goes unverified | RESOLVED, issue #5636, PR #6061: filter now covers the ADR directory a citation resolves under. A file or function citation resolves to any repo path, so a test fails when a cited target falls outside the filter; the corpus cites none today | n/a | n/a |
| `memory-validation.yml:38` | `validate-memories` | `memory_enhancement verify-all` | RESOLVED by deletion, issue #5626; the same gap survives in the two rows above and below | RESOLVED by deletion, issue #5626 | n/a | n/a |
| `citation-verify.yml` | `verify-citations` | `memory_enhancement verify-all` | the same gap, closed the same way. The filter also gains `scripts/**/*.py`, matching memory-health | RESOLVED, issue #5636, PR #6061: see the memory-health row | n/a | n/a |

### Legitimate, and why

Recorded so a later scan does not re-triage them. Two patterns account for
most: the filter glob equals the validator's file-type or directory domain
(`yaml-lint.yml`, `validate-paths.yml`,
`validate-spec-id-uniqueness.yml`, the deleted `validate-planning-artifacts.yml`,
`validate-artifact-retention.yml`, `validate-plugin-manifests.yml`,
`skillbook-validation.yml`, the deleted `slash-command-quality.yml`,
`skill-passive-compliance.yml`, `hook-contract-check.yml`,
`validate-rule-activation-coverage.yml`, `validate-plugin-version-bump.yml`,
`passive-context-budget.yml`, `cli-smoke.yml`), or the
check is inherently PR-scoped and asks a question about this diff
(`ai-spec-validation.yml`, `investigation-claim-backstop.yml`,
`synthesis-panel-gate.yml`, `test-codeql-integration.yml`).

Four deserve their reasoning kept, because they are the shapes worth copying:

- `instruction-budget.yml:36` carries no filter at all and runs on every
  trigger. This is the already-fixed precedent `ci-scripts.md` cites.
- `validate-adr-number-uniqueness.yml` carries no filter either, since issue
  #5114. Two PRs each green against their own base can merge into a tree with
  two files sharing one ADR id, so the id check runs on every PR and every push
  to `main`. `tests/ci/test_adr_uniqueness_workflow_unconditional.py` pins it.
- `validate-generated-agents.yml:48` gates a whole-tree generator diff behind a
  filter, and a co-located test, `tests/ci/test_frontmatter_gate_paths_filter.py`,
  asserts the filter still covers everything the gate scans. The filter cannot
  drift out from under the validator without that test failing.
- `agent-skill-discriminator-check.yml:54` moves the whole-corpus
  measurement off the diff filter onto an unfiltered schedule trigger. The
  software-engineering-library-activation workflow did the same until it was
  deleted on 2026-11-25.

### Adjacent finding, not counted as a defect here

`investigation-claim-backstop.yml:11` has a differently shaped gap: its
top-level path filter requires an allowlisted investigation path to appear in
the diff before the workflow runs at all. A commit that falsely claims
`SKIPPED: investigation-only` while touching zero allowlisted paths is never
checked. That is a trigger inversion rather than a whole-tree-behind-a-diff
mismatch, so it is recorded here and not counted in the 6.

### Unverified for this section

No row was checked against branch protection. Every "required check" reference
in these workflows is the workflow's own comment, not a reading of
`repos/.../rules/branches/main`. The `codeql-analysis.yml` and `pytest.yml`
verdicts also assume `merge_group` events actually fire in this repository,
which the YAML alone cannot establish.

## Retired: hardened by issue #2808

Four workflows previously in this class. Each had a step meant to detect a
problem that converted its own crash, or its findings, into a green run.
`tests/workflows/test_workflow_fail_open_guards.py` pins the hardened contract
so the suppression cannot return without a test failing first.

| Path | What it was | What pins it now |
|---|---|---|
| `audit-hook-bypass.yml` detection step | `\|\| true` around the detector | the step classifies the exit code, fails on `>=2`, and treats missing JSON as a failure rather than `indicator_count=0`; the contract lives in `scripts/ci/run_hook_bypass_audit.py` per ADR-006 |
| `pytest.yml` security job | bandit behind `\|\| true` | ruff security rules (bandit's replacement) gate with no `\|\| true`; a CodeQL `upload-sarif` step publishes findings with `if: always()` |
| `memory-validation.yml` verify and parse steps | pipefail aborting before the exit code was captured, and a default-to-pass parse | nothing, and nothing needs to: issue #5626 deleted the workflow and `scripts/ci/parse_memory_validation_results.py` with it. The checks it ran are enforced by lefthook, the required `Validate PR` check, and `citation-verify.yml` |
| `drift-detection.yml` JSON re-run | stderr and the exit code both swallowed | fails on exit `>=2`, since exit 1 is the expected drift path for that step |

Note that the "Report findings" step at `audit-hook-bypass.yml:71-75` runs the
detector a second time, listed in Group 2 above. The step prints readable
output and never fails. It is not the detection step #2808 hardened.

## Owner, expiry, and review date

Assigned 2026-09-29. Issue #5636 requires an owner and a review date per entry.
Every non-resolved row names `rjmurillo` as owner, the repository owner, because
no row names another. The classes:

| Class | Rule | Expiry |
|---|---|---|
| `A` | Fail closed now. A required gate that passes without running is a false green (issue #5738, security.md MUST 7). Fixed in the PR named in the row. | the fixing PR |
| `B` | Keep non-blocking. The path is advisory, informational, not applicable, or already re-asserted downstream. Each row says why. | the date in the row, when the row is re-read |
| `C` | Needs an owner policy call: hardening would block real work today, or the design is open. Not decided in this file. | 2026-10-31, the date the decision is due |
| `RESOLVED` | The construct no longer exists or was already fixed. | n/a |

Counts on 2026-09-29, 72 classified rows: `A` 4, `B` 47, `C` 10, `RESOLVED` 11.

Update 2026-10-01: owner decision D24 (issue #5636) moved the two canonical-citation rows to `A`, hardened by the count ratchet in PR #6058. The counts above are not recomputed.

Update 2026-10-11: issue #6182 moved two A rows to B and resolved one B row; counts not recomputed. The three `ai-spec-review.yml` rows cite the `continue-on-error: true` line of their step, read at `6c68e2390`, the last commit to that workflow.

Update 2026-11-01: each scoped `continue-on-error` in `semantic-pr-title-check.yml` and `ai-spec-review.yml` now has a one-line comment naming the artifact that shows it stayed advisory (the typed `[STATE]` log line, or the classify step's `Result:` line). The five rows cite the current line of each `continue-on-error: true`, and the two Group 2 `ai-spec-review.yml` rows that read `UNDOCUMENTED` are now `DELIBERATE`. The `pr-validation.yml:144` row stays `UNDOCUMENTED` because a comment in that file cannot take the comment-only exemption from the security review marker gate: its existing text `*schema*` at line 182 matches the YAML alias check, so any edit to the file needs a marker. Counts not recomputed.

Update 2026-11-25: the owner deleted every job gated by an agent-* environment (ADR-057, the `/spec` CI leg amendment of that date). The five rows for `ai-spec-review.yml`, `post-pr-retrospective.yml`, and `software-engineering-library-activation.yml` are now `RESOLVED` by deletion. The `check_spec_failures.py` row was reworded on 2026-11-26 to say the model review no longer runs. Counts are not recomputed.

Update 2026-12-15 (UTC): the `pr-maintenance.yml` orphan-commit row is now `RESOLVED`. The v0.7.0 fail-closed verification removed the flag, because the reporter wrapper already exits 0 for findings and for a detector crash. Its allowlist entry is removed. The other 10 `continue-on-error` steps keep their rows; `.project-toolkit/metrics/failclosed-verification-v0.7.0/continue-on-error-steps.md` gives the reason for each one as read on 2026-12-15 (UTC). Counts are not recomputed.

Update 2027-01-01 (UTC, issue #8692): an agent read the 42 class B rows that expired on 2026-12-31 again, at `994cec451`, and corrected their citations and text. No class changed. The new dates are proposals of that agent for the owner, and they differ so that the rows do not all expire on one day. 2027-02-12: the 2 rows whose construct can be removed. 2027-02-24 and 2027-02-26: the 17 rows that hid more than they said and the row at `checks_copilot.py:32-72`, whose open question is not decided; all 18 need the owner's view. 2027-03-10, 2027-03-12, 2027-03-19, and 2027-03-24: the other hook, validator, and workflow rows. Counts by class are not recomputed.

A `B` row that reaches its expiry without a re-read is a defect in this file,
not permission to keep the path open. Validate Spec Coverage has been
deterministic since issue #6182 and its verdict comes only from the acceptance
checkboxes in the PR body, so no model quota state affects it.

Line numbers in the Path column were read at `16ed125`, and those of the 42 rows in the 2027-01-01 update at `994cec451`. The class of each
row was re-checked against `b0e96997f` by searching the workflow tree for the
construct, and one row (`skill-passive-compliance.yml:90`) no longer exists
there.

## Keeping this file honest

This inventory is prose, and prose rots. Three specific ways it will drift:

1. A new `continue-on-error: true` lands in a workflow and nobody adds a row. Closed for this construct and for `SKIP_` toggles since decision D17: `check_bypass_allowlist.py` fails on an unlisted use, so the new one needs an allowlist entry with an owner and an expiry. It does not find a `|| true`, a toggle without `SKIP_` in its name, or a toggle assembled at run time.
2. A path listed here is hardened, and the row still says it fails open.
3. A cited line number moves and the citation silently points at the wrong code.

Nothing in this file detects the second and third, and the first is detected only for the constructs named above. That is a real gap and it is
named here rather than papered over: a ratchet that counts fail-open constructs
per surface and fails when the count exceeds what this file records is the
mechanism that would close it, and it is not in this change.

Two smaller traps for whoever extends this file:

- `.agents/governance/` is excluded from markdown linting. Running the
  repository's markdown gate against this file reports
  `Markdown linting selected 0 of 1 target(s)`, which is a PASS meaning
  "not linted", not "clean". Do not read that PASS as a check on this file.
- Cite line numbers with the ref they were read at. The paragraph that starts
  "Line numbers in the Path column" names the refs for this file.
