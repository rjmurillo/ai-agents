# DevOps: Unified Validation Runner Pattern

## Context

Issue #325: Create unified shift-left validation runner script.

## Solution

**Script**: `scripts/validation/pre_pr.py`

Unified validation orchestration that runs all shift-left validations in optimized order.

## Key Features

1. **Optimized validation order**: Fast checks first (session end, tests, markdown), slow checks last (path normalization, agent drift)
2. **Quick mode**: `--quick` skips YAML Style Validation, Path Normalization, and Agent Drift Detection. Dated measurements found a small saving: 57.19s full against 55.84s quick on 2026-08-06 (one run per mode). On 2026-08-19 the four gates that quick mode skipped then took 1.89s of a 103.25s full run, and a quick run took 97.40s. Path Normalization was a stub that skipped at 0.00s in the 2026-08-06 run. It is a real gate now and took 8.7s to 14.5s alone on 2026-12-28 (6 runs, busy host), so measure both modes before you quote a saving. Sources: the `decision-a-documented-quick-flag-saving-*` memory for 2026-08-06, `.project-toolkit/qa/2026-08-19-issue-5158-shift-left-doc-accuracy.md` for 2026-08-19. (Corrected 2026-12-28: this line claimed 50 to 90 seconds with no measurement behind it.)
3. **Run-all, aggregate at the end**: `run_all_validations` in `scripts/validation/pre_pr_sequence.py` issues 35 sequential `run_validation` calls with no early exit, so one failure does not stop the rest. You see every failure in one run. (Corrected 2026-07-28: this section previously claimed fail-fast, which the code has never done.)
4. **Consistent status indicators**: [PASS], [FAIL], [WARNING], [SKIP], [RUNNING]
5. **NO_COLOR support**: Respects CI environments
6. **Clear fix suggestions**: Actionable error messages with remediation steps
7. **Performance metrics**: Track duration, pass/fail counts

## Validation Sequence

1. **Session End** (2-5s): Validate latest session log
2. **Unit Tests**: no such gate. `validate_pester_tests` was deleted with the Pester stage (issue #4661), and the `--skip-tests` flag that nominally skipped it was itself removed once it was found to be parsed and never read. Passing `--skip-tests` now fails with argparse exit code 2. Run pytest directly with `uv run pytest tests/`
3. **Markdown Lint** (5-10s): Auto-fix and validate markdown
4. **Path Normalization** (skipped by `--quick`): Check for absolute paths
5. **Planning Artifacts**: no such gate. Deleted on 2026-12-25 because nothing writes the format it checked. See `.project-toolkit/analysis/planning-artifacts-gate-chestertons-fence.md`
6. **Agent Drift** (0.09s on 2026-08-06, skipped by `--quick`): Detect semantic drift

## Performance

Measured 2026-08-06, one run per mode on one branch, with Path Normalization still a stub: full 57.19s, quick 55.84s.

## Integration Points

### Pre-Push Hook

The runner is wired into lefthook pre-push, not a `.githooks/` script (`.githooks/pre-commit` no longer exists):

```yaml
# lefthook.yml, job pre-pr-validation (excerpt, 2026-12-28)
- name: pre-pr-validation
  timeout: 20m
  run: uv run --frozen python scripts/validation/pre_pr.py --compact --jobs 8
  env:
    SKIP_AUTOFIX: "1"
```

Neither the runner nor a pre-push job runs the test suite. ADR-104 removed the `python-tests` job on 2026-11-26. A few gates still run targeted pytest files. CI runs the suite. To run the selected tests by hand:

```bash
uv run python scripts/validation/git_hook_policy.py pytest
```

Run the runner by hand with:

```bash
uv run python scripts/validation/pre_pr.py
```

### Developer Workflow

```text
Make changes → Quick validation → Fix → Commit → Full validation → Create PR
```

## Exit Codes

- 0 = PASS (all validations succeeded)
- 1 = FAIL (one or more validations failed)
- 2 = ERROR (environment or configuration issue)

## Future Enhancements

1. **Parallel execution**: Add a `--parallel` flag for independent validations
2. **Incremental validation**: Skip unchanged files
3. **Watch mode**: Auto-run on file changes
4. **IDE integration**: VS Code task definitions

## Related Files

- `scripts/validation/pre_pr.py` - Main validation runner
- `scripts/validation/pre_pr_sequence.py` - The ordered check sequence
- `.project-toolkit/devops/validation-runner-pattern.md` - DevOps pattern documentation
- `lefthook.yml` - Pre-push wiring (job `pre-pr-validation`)

Both `.agents/SHIFT-LEFT.md` and `.githooks/pre-commit` were listed here until 2026-07-28. Neither exists; lefthook replaced the `.githooks/` layout.

## Lessons Learned

1. **Measure a fast mode before you credit it**: quick mode saved 1.35s on 2026-08-06 (55.84s against 57.19s). This line claimed 30s against 90s with no measurement until 2026-12-28
2. **Seeing every failure at once beats stopping early**: the runner aggregates all 35 checks instead of halting, so one push surfaces the full list
3. **Clear fix suggestions are essential**: Generic error messages are useless
4. **Consistent status indicators improve scannability**: Text-based indicators easier to scan than emojis

## Session

Session 87: 2025-12-23
Branch: docs/velocity
Issue: #325
