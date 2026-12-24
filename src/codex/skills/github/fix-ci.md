---
name: fix-ci
description: Autonomously inspect failing GitHub Actions CI checks, fetch logs, analyze
  failures, and implement fixes without user approval. Integrates with get_pr_check_logs.py
  for log retrieval. Use for "fix ci", "why is ci failing", "debug ci failures".
license: Apache-2.0
version: 1.0.0
metadata:
  domains:
    - github
    - ci-cd
    - debugging
    - automation
  type: workflow
  timelessness_score: 8
  inputs:
    - pr-number
    - current-branch
  outputs:
    - fixed-code
    - commit
    - ci-status
---

# Fix CI Skill

Autonomous workflow for debugging and fixing failing GitHub Actions CI checks.

---

## Triggers

| Phrase(s) | Action |
|-----------|--------|
| `fix ci`, `fix ci failures`, `fix failing checks` | Full autonomous fix workflow |
| `why is ci failing`, `debug ci` | Analyze failures, report findings |
| `get ci logs for #123` | Fetch failure logs only |

---

## Quick Reference

| Phase | Script/Tool | Purpose |
|-------|-------------|---------|
| 1. Identify PR | `gh pr view --json` | Resolve target PR |
| 2. Check Status | `get_pr_checks.py` | Get failing checks |
| 3. Fetch Logs | `get_pr_check_logs.py` | Extract failure snippets |
| 4. Analyze | Agent analysis | Categorize and plan fixes |
| 5. Implement | Edit/Write tools | Apply code changes |
| 6. Commit | Git operations | Push fixes |
| 7. Verify | `get_pr_checks.py` | Confirm CI passes |

---

## Process

### Phase 1: Identify Target PR

Determine which PR to analyze:

```text
Current branch has open PR? --> Use that PR
User specified PR number?   --> Use specified PR
Otherwise                   --> Ask user for PR number
```

**Command:**

```bash
gh pr view --json number,state,headRefName 2>/dev/null
```

**Failure Handling:** If no PR found, prompt user for PR number or URL.

### Phase 2: Fetch Check Status

Use the GitHub skill to retrieve CI check status:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/get_pr_checks.py --pull-request <PR_NUMBER>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

**Parse output to identify:**

- Failing checks: `Conclusion` in (FAILURE, CANCELLED, TIMED_OUT, ACTION_REQUIRED)
- Pending checks: `State` in (IN_PROGRESS, QUEUED)
- External checks: Non-GitHub Actions URLs (note as out-of-scope)

**Decision Point:**

- `MissingRequiredChecks` non-empty and `MissingRequiredQueued` false --> Follow [Required check never reported](#required-check-never-reported)
- `MissingRequiredChecks` non-empty, `MissingRequiredQueued` true, and `FailedCount` 0 --> The head commit is inside the grace window (45 minutes by default), so the check may be queued. Run `get_pr_checks.py --wait --required-only --timeout-seconds 540` again; do not close and reopen yet. A failed check ends the wait at once, so take the Failures bullet instead
- All passing --> Report success, exit
- Pending only --> Wait or report status
- Failures --> Continue to Phase 3

### Phase 3: Fetch Failure Logs

For failing GitHub Actions checks, retrieve logs:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/get_pr_check_logs.py --pull-request <PR_NUMBER> --max-lines 200 --context-lines 40; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

**Output structure:**

```json
{
  "CheckLogs": [
    {
      "Name": "build",
      "RunId": "12345678",
      "LogSource": "run-failed",
      "Snippets": [
        {
          "Job": "build",
          "Step": "Compile",
          "LineNumber": 142,
          "MatchedLine": "error TS2322: Type 'string' not assignable to 'number'",
          "Context": "... surrounding lines ..."
        }
      ]
    }
  ]
}
```

`Job` and `Step` are present when `LogSource` starts with `run-` or is `job-failed`. A `job` log names neither, and `gh` often gives the step as `UNKNOWN STEP`. Read `FailedSteps` in both cases. Every snippet leaves out the variables of a step's `env:` block and gives their count. To check an environment value, read the workflow file.

### Phase 4: Analyze Failures

For each failure snippet, determine:

**Error Type Classification:**

| Pattern | Category | Fixable |
|---------|----------|---------|
| `error CS\d+`, `error TS\d+` | Compile error | YES |
| `FAILED.*test`, `Expected.*Received` | Test failure | YES |
| `prettier.*check`, `eslint` | Lint/format | YES |
| `npm ERR!`, `dotnet restore failed` | Dependency | MAYBE |
| `secret.*not found` | Missing secret | NO (blocked) |
| `rate limit`, `timeout` | Infrastructure | RETRY |

**Root Cause Analysis:**

1. Identify affected file(s) and line numbers
2. Determine expected vs actual behavior
3. Check if error is in code we can modify

**Decision Matrix:**

- Fixable in code --> Continue to Phase 5
- Requires secrets/config --> Log as BLOCKED, skip
- Infrastructure issue --> Suggest workflow re-run

### Phase 5: Implement Fixes

For each fixable failure:

1. **Read** the relevant source file(s)
2. **Understand** the failure context from snippets
3. **Implement** the fix using Edit tool
4. **Validate locally** if possible:
   - Test failures: Run specific test
   - Lint errors: Run linter
   - Build errors: Attempt local build

**Do not stop for user approval.** Proceed autonomously.

### Phase 6: Commit and Push

After all fixes implemented:

```bash
git add -A
git commit -m "fix: resolve CI failures" \
  -m "- [List each fix made]" \
  -m "Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
git push
```

### Phase 7: Verify

Wait for CI to re-run:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/get_pr_checks.py --pull-request <PR_NUMBER>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

**Report final status to user.**

---

## Required check never reported

A PR can look green while a required check has no run at all. `get_pr_checks.py`
reports this as `MissingRequiredChecks` and a `MISSING` summary line. Without `--wait` it exits 1 even when the check is only queued (WARNING summary), so read `MissingRequiredQueued` rather than the exit code.
`why_pr_blocked.py` lists the same names under `MissingRequired`. No log exists to
fetch and no code change fixes it, so skip Phases 3 to 6.

Queued is not stranded. An aggregate check such as "Run Python Tests" is created
only after its split jobs finish, 10 to 35 minutes after a push. Both scripts start
from the head commit committer date (GraphQL `committedDate`) and treat a missing check as queued for 45 minutes
(`--missing-grace-seconds`, default 2700). A `committedDate` more than 5 minutes in the future closes the window,
because the author controls that date. `get_pr_checks.py` also reads the earliest check suite `createdAt`
(reported as `HeadPushedAt`) and keeps the window open only while both dates are inside it;
`why_pr_blocked.py` uses the commit date alone. Inside that window `get_pr_checks.py`
reports `MissingRequiredQueued: true` and `--wait` keeps polling (exit 7 at timeout);
`why_pr_blocked.py` lists the names under `QueuedRequired`. Past the window, or when
the date is unknown, `why_pr_blocked.py` lists them under `AbsentRequired` and
`get_pr_checks.py` reports `MissingRequiredQueued: false`; the recovery below applies.
The committer date is when the commit was made, not when it was pushed. A commit made
locally and pushed later can skip the grace window while its aggregate check is still queued.

### Diagnose

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/get_pr_checks.py --pull-request <PR_NUMBER> --output-format json; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/why_pr_blocked.py --pull-request <PR_NUMBER> --output-format json; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

Confirm `MissingRequiredChecks` is non-empty with `MissingRequiredQueued` false (from
`get_pr_checks.py`), or `AbsentRequired` is non-empty (from `why_pr_blocked.py`). Confirm no reported check is failing
(`FailedCount` is 0, or `FailingRequired` is empty) and none is pending
(`PendingRequired` is empty). If checks are failing or pending, use the standard
workflow instead.

### Recover without a new commit

1. Close the PR: `( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/close_pr.py --pull-request <PR_NUMBER> --comment "Close and reopen to re-fire pull_request workflows"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )`.
2. Reopen it: `( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/reopen_pr.py --pull-request <PR_NUMBER>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )`.
3. Re-run `get_pr_checks.py` after a minute. `MissingRequiredChecks` should shrink to empty.

Reopening fires the `reopened` pull_request event. Every active pull_request
workflow listens for it except the close-only one (`milestone-tracking.yml`); `tests/workflows/test_pull_request_reopened_triggers.py`
enforces that list (issue #4827). Observed on PRs #4009, #4110, and #4095 (issue
#4359): 0 pull_request runs on the head SHA before reopening, 36 to 37 after.

### If a check is still missing

A workflow whose trigger list omits `reopened` stays silent. Read its
`pull_request.types` in `.github/workflows/`. If it lists `edited`, edit the PR
title or body to fire that event. Otherwise a new commit (`synchronize`) is the
only trigger left; report it rather than pushing an empty commit unasked.

---

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Fixing without reading logs | Guessing wastes time | Always fetch and analyze logs first |
| Modifying workflow YAML for quick fixes | Creates technical debt | Fix root cause in code |
| Ignoring external CI | Incomplete picture | Note external checks, provide URLs |
| Committing without local validation | May introduce new failures | Run local checks when possible |
| Stopping for approval on obvious fixes | Defeats autonomous purpose | Trust the analysis, proceed |
| Hardcoding run IDs | Brittle | Extract from URLs dynamically |

---

## Scope Limitations

### In Scope

- GitHub Actions workflow failures
- Build errors (compilation, syntax)
- Test failures (assertions, exceptions)
- Lint/format violations
- Code-level fixes in repository files

### Out of Scope (Note and Skip)

- External CI systems (Buildkite, CircleCI, Jenkins)
- Failures requiring secrets or environment variables
- Infrastructure issues (GitHub outages, rate limits)
- Workflows outside the repository
- Permissions or authentication failures

**For out-of-scope items, document:**

```text
SKIPPED: [Check Name]
Reason: [External CI | Requires secrets | Infrastructure issue]
Details URL: [URL for manual investigation]
```

---

## Verification Checklist

Before claiming completion:

- [ ] All failing checks analyzed
- [ ] Fixable errors addressed
- [ ] Out-of-scope items documented
- [ ] Changes committed and pushed
- [ ] CI re-run triggered
- [ ] Final status reported

---

## Extension Points

1. **Additional Error Patterns:** Add to Phase 4 classification table
2. **Local Validation Commands:** Extend Phase 5 for new languages/frameworks
3. **External CI Integration:** Future support for Buildkite, CircleCI APIs
4. **Retry Logic:** Auto-retry infrastructure failures
5. **Learning Loop:** Store successful fix patterns for future reference

---

## Dependencies

| Dependency | Type | Stability |
|------------|------|-----------|
| `gh` CLI | External | Stable |
| `get_pr_checks.py` | Internal | Stable |
| `get_pr_check_logs.py` | Internal | Stable |
| GitHub Actions API | External | Stable |
| Python 3.12+ | External | Stable |

---

## Example Session

```text
User: fix ci

Agent: Checking PR status for current branch...
       PR #456 has 2 failing checks.

       Fetching failure logs...

       FAILURE 1: build (ubuntu-latest)
       Error: src/utils.ts(42,5): error TS2322: Type 'string' is not assignable to type 'number'

       FAILURE 2: test (ubuntu-latest)
       Error: FAIL src/__tests__/utils.test.ts
              Expected: 42
              Received: "42"

       Analyzing... Both failures stem from type mismatch in src/utils.ts:42

       Implementing fix...
       [Edit src/utils.ts - convert string to number]

       Running local validation: npm test -- utils.test.ts
       Tests pass locally.

       Committing and pushing...
       Waiting for CI...

       CI Status: All checks passing.
       Fix complete.
```

---

## Related Skills

| Skill | Relationship |
|-------|--------------|
| github | Parent skill with get_pr_check_logs.py |
| pr | Handle review comments on PRs |
| code-review | Review fixes before committing |
