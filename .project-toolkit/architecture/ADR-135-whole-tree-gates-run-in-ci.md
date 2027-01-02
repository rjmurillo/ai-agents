---
id: ADR-135
status: accepted
date: 2027-01-01
decision-makers: []
supersedes: []
superseded-by: null
explainer: null
implemented: true
review-by: null
---

# ADR-135: Whole-Tree Pre-PR Gates Run In CI, Not In Each Push

## Status

Accepted. The `adr-review` panel of six seats reached consensus in round 2 on
2027-01-01, and the review set this status. No person is named as decision
maker, and the owner can reopen the record with a new review. The panel set one
condition, and the amendment of 2027-01-01 widened it. The pull request merges only after
a CI run on its head shows all 126 gates of `pre-pr-gates`, no SKIP, and a time inside the
210 second limit of the worker pool. The same run must pass `hook-replay`,
`semgrep-changed-files`, and `cli-e2e`. Before the amendment the count was 39 gates.

This record extends the
ADR-104 amendment of 2026-11-27. ADR-104 is at its limit of 1000 lines. It says
that its next amendment first moves the amendments of 2026-11-26 and 2026-11-27
to a successor record. This record does not do that move. It holds the new
decision, and one table row in ADR-104 points here. For the gates of `pre_pr.py`,
Decision 1 replaces the test of the 2026-11-27 amendment, which did not look at
cost. The other rules of ADR-104 do not change. Two of its statements are now history: rule 9 lists `worktree-gc-report`
as a pre-push reporter, and the 2026-11-26 amendment keeps the Python syntax
gate and Rule Lossless Fixtures in the hook as fast feedback.

**Amended 2027-01-01 (owner direction): local hooks are fast feedback, and CI is the
gate.** See the amendment at the end of this record. It replaces Decisions 1, 6, and 7
and the section What Stays In The Hook. Where the text above it says that `pre_pr.py`
runs in the hook, the first Revert Path included, read it as history.

## Context

The owner reported on 2027-01-01 that pushes take too long, that CPU is the
binding constraint on the host, and that CI already runs the tests. The same
owner ruled on 2026-11-27: "CI runs the tests. We do not force a heavy pass
locally. CI scales well beyond the host." (ADR-104, Amendment 2026-11-27.) That
amendment moved two gates and kept the rest of `pre_pr.py` in the hook, because
no workflow ran it and its gates "are not mapped to CI one by one".

Measured on 2027-01-01 at `c1f25aba8`, on the 8-CPU factory host with 119
registered worktrees and a load average of 14 to 36. CPU is user plus system
time of the process and its children. Each row is one run. The table shows where
the cost was. It is not the measured effect, which is under Consequences.

| Part of the pre-push hook | CPU seconds | Can it block a push? |
|---|---|---|
| `pre-pr-validation` (sum of 134 gates, none failed) | 431 | Yes |
| `worktree-gc-report` | 37.1 | No |
| `path-normalization` | 14.6 | Yes |
| `python-unused-arguments` | 2.9 | Yes |
| `python-unreachable-statements` | 1.8 | Yes |

Three facts make this cost a throughput problem:

1. Most of the cost does not depend on the diff. The expensive gates read the
   whole tree, so a push of one Markdown line pays for all of it.
2. The factory lanes share one lock around each push
   (`factory-heavy-turn.lock`). CPU time and idle waits inside a push delay
   every lane.
3. The hook also waited up to 60 seconds for the host load to fall before it
   started the gates. When the load stays high, the push spends the full wait
   and then runs anyway. How often that happened was not measured.

## Decision

1. **A gate of `pre_pr.py` runs in CI, not in the pre-push hook, when it reads the
   whole tree and costs more than 1 CPU second on the factory host.** Each such gate names
   its CI job in `_Gate.ci_owned_by` (`scripts/validation/pre_pr_sequence.py`). Inside the hook it records a
   visible SKIP with the reason `policy.ci_owned`. On 2027-01-01 that is 42 of
   139 gates; 2 had an owner before this record. A gate at 1 CPU second or less
   stays, because a CI round trip costs more than the run.
2. **One CI job runs the gates that no single job already owned.** `pre-pr-gates` in
   `.github/workflows/pytest.yml` runs
   `pre_pr.py --ci-owner "pytest.yml pre-pr-gates"`. It has no `if:` and no
   `needs:`. `test-result` needs it, so the required check `Run Python Tests`
   fails when it fails. It owns 39 of the 42 gates (2027-01-01). `Index Line
   Endings` names the existing `line-endings-guard` job instead. Count Ratchets
   and Generated Artifact Staleness keep their owners.
3. **The registry is the only list.** The hook's skip and the CI job's selection
   read the same `ci_owned_by` value. Nobody copies gate names into YAML.
4. **In an owner run, a SKIP is a failure.** The hook already skipped the gate,
   so a second skip means that nothing ran it. An owner run drops every SKIP
   exception from the evidence policy, so a typed SKIP blocks with exit 2. An
   owner that no gate names also exits 2. Two gates can print `[SKIP]` and still
   return success when the directories that they scan are absent
   (`check_vendor_portability.py`, `check_skill_memory_references.py`). This
   repository has those directories.
5. **`path-normalization` and `worktree-gc-report` leave `lefthook.yml`.** The
   first becomes an owned gate. The second cannot fail, and ADR-104 rule 9
   gives a reporter a local slot only when its output changes what the
   developer does in the next minute. An operator runs
   `scripts/maintenance/gc_worktrees.py` on demand.
6. **The load wait falls from 60 to 10 seconds** (`HEADROOM_WAIT_SECONDS`). The
   slot wait, the slot count, and the growth of the worker deadline under load
   (ADR-134) do not change. The value is a judgment: a wait must cost less than
   the run that it protects, which took 24 to 50 seconds in the paired trials
   (2027-01-01). No experiment compared values.
7. **Two more gates use the result of a fast-stage job.** `python-unused-arguments`
   and `import-boundaries` ran in the fast stage and again inside `pre_pr.py`.
   Their gates now set `already_run_by`, as two others did before.

A direct `pre_pr.py` run sets no marker, so it still runs every gate.

### What Stays In The Hook

- A gate that looks at the changed files only, because its cost follows the
  diff.
- A gate at or below the limit of Decision 1.
- The fast-stage jobs `python-unused-arguments` (2.9 CPU seconds, 2027-01-01),
  `import-boundaries` (2.9), and `python-unreachable-statements` (1.8). Each one
  also has a gate in `pre_pr.py`, and `already_run_by` skips that gate in the
  hook, so a push pays once. This record does not move the jobs. CI also runs
  the first two, so they are the next candidates.
- `Serena Memory Worktree Scope` (4.8 CPU seconds, 2027-01-01), an advisory that
  reads the worktrees of this machine.
- `Active Plan Closeout Advisory` (7.5 CPU seconds, 2027-01-01). It asks the
  GitHub API about local plan files, and CI would add a token and a network
  dependency to a required check.
- `security-scan`, `workflow-local-run`, and the two CLI smokes. ADR-104 names
  the CI gap of each one, and this record does not close those gaps.

## Prior Art Investigation

### What Currently Exists

- **Structure being changed**: `pre_pr.py` in the pre-push hook, and the
  `ci_owned_by` field that `aa02ac247` (2026-11-27, PR #7874) added.
- **`worktree-gc-report`**: `4dd487a83` (2026-08-02, PR #4214) wired it into the
  hook. Issue #4193 asked for a caller, because the script had none and one
  machine held 132 worktrees.
  `785921896` (2026-08-03, PR #4294) then stopped it from blocking pushes.

### Historical Rationale

The gates were local because a local failure arrives before a CI round trip, and
because no workflow ran `pre_pr.py`. The GC report was in the hook so that
stale worktrees would be seen.

### Why Change Now

The host now serves many lanes at once, and every push pays for the local signal.
How often a moved gate stopped a bad push is not known. No gate failed in the one
measured run, and one run does not show a rate. The third trigger below says how
to count it. The output of the GC report
did not reach the developer: the hook prints only the output of failed jobs, and
this job could not fail. The host held 119 worktrees on 2027-01-01 with the
report in place, against the 132 that issue #4193 recorded without it. Those are
two dates and not a controlled comparison.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|---|---|---|---|
| Make each gate faster | Keeps the early signal | 39 separate changes; the whole-tree read stays | The cost is the scope, and the owner ruled that heavy passes go to CI |
| Run gates only when a related path changed | Keeps part of the early signal | A whole-tree count cannot be decided from a diff (ADR-104, `rule-ci-scripts.md`) | A wrong path filter hides a failure |
| Remove `pre-pr-validation` from the hook | Removes the rest of the gate cost too | Some gates that stay have no CI job | It would remove the only run of those gates before merge |
| Lower `--jobs` | Smaller peak | Every gate still runs, so the work stays | It spreads the same work over a longer push |
| One dedicated workflow for each gate | Finer check names | 39 jobs with their own setup cost | More runner time and more YAML for the same verdict |

### Trade-offs

A whole-tree failure now appears on the pull request and not at the push. The
author needs a second push to fix it. `pre_pr.py --ci-owner "pytest.yml
pre-pr-gates"` runs the same gates locally for a change that is likely to touch
them. On a loaded host that run can stop at the 210 second limit of the worker
pool. One run on 2027-01-01 at a load of 32 did: 32 gates passed and 7 reported
`reason=timeout`. A run without `--jobs` has no such limit.

## Consequences

### Positive

- The whole pre-push hook uses fewer CPU seconds for a push of one Markdown change
  on the 8-CPU factory host: mean 88.0, down from 489.0 (2027-01-01, 5 paired
  trials). The difference is 401.0, with a 95% interval of 385.2 to 416.8.
- Mean wall time of the same pushes is 37.1 seconds, down from 211.1. The
  difference is 174.0, with a 95% interval of 107.8 to 240.2.
- All 10 trial pushes passed the hook. The trials cover this one kind of push, and
  say nothing about a push that changes Python files or workflows. Each trial clone
  had one worktree, so the cost of `worktree-gc-report` on a host with many
  worktrees is not in the difference. The
  [claims ledger](../critique/ADR-135-claims-ledger.md) holds the protocol and each run.
- A push waits at most 10 seconds for load, not 60, while it holds the shared
  lock.
- CI runs 39 more gates on each pull request into `main` and in the merge group.
  A change from the web editor, from the API, or from a clone without hooks can
  no longer avoid them. Two of the 39 only warn, as they did in the hook:
  `Canonical Citation Check` and `Closure Manifest (advisory)`.

### Negative

- A failure in a moved gate costs a CI round trip.
- A branch with no pull request gets no run of the moved gates. A pull request
  into a branch other than `main` gets none either, until its base is `main`.
- On a push to `main` the gates that compare with a base ref find no difference.
  The pull request and merge group runs are the real check.
- A lane that runs `pre_pr.py` directly before it pushes still pays for all 139
  gates (`.project-toolkit/factory/improvement-loop/prompts/gate.md`, condition
  4). This record changes the hook only.
- `scripts/factory/heavy_turn.py` still waits up to 300 seconds for a load under
  14 while it holds the shared lock. Its default serves every heavy command, so
  this record does not change it. `--load-wait` sets it for one command.
- CI does more work. Some moved gates also have their own workflow, so CI runs
  them twice. This record does not remove those workflows, because some are
  required checks.
- Nothing prompts an operator to remove stale worktrees.
- With a 10 second load wait, more pushes start under load. The slot count
  (3 by default) still limits how many run at once.

### Neutral

- `pre-pr-gates` obeys the 10 minute cap of ADR-104 (Amendment 2026-12-24,
  Decision 4).
- CI tests the merge of the branch and its base, and the hook tests the branch.
  The two can differ when `main` moved, as for every other check in CI.

## Impact on Dependent Components

| Component | Dependency | Update | Risk |
|---|---|---|---|
| `tests/validation/test_pre_pr_sequence_registry.py` | Checks the order and the skips in the hook | Reads the owned gates from the registry | Low |
| `tests/validation/test_pre_pr_ci_owned_gates.py` | Pins the owned gates and checks each owner job | Exact list of 42 names; covers `pre-pr-gates` | Low |
| `tests/ci/test_worktree_gc_wiring.py` | Pinned the GC job | Now checks that no hook runs the report | Low |
| `.agents/governance/promotion-applicability.json` | Lists typed CI results | One new entry | Low |
| `.project-toolkit/devops/SHIFT-LEFT.md` | Lists jobs and counts | Updated | Low |

## Re-evaluation Triggers

- The gates of `pre-pr-gates` take more than 150 seconds on a pull request. The
  worker pool stops at 210 seconds, long before the 10 minute cap of the job.
- A push reports `reason=timeout` at a load where the old wait of 60 seconds would
  have helped. No rate from before the change exists. The lane that sees it reports
  it, as for each failed push.
- More than 1 in 10 pull requests in a month need a second push only because a
  moved gate failed. Whoever reviews this record counts them from the
  `pre-pr-gates` runs in `pytest.yml`. Then move the gate that fails most back.
- `test_pre_pr_ci_owned_gates.py` reports that an owner job has a job-level
  `if:`, a `paths` filter, or no required check.

## Revert Path

Revert the squash-merge commit of the pull request that added this record. To
move one gate back, change its row from `_CI_Gate` to `_Gate` (for `Index Line
Endings`, remove its `ci_owned_by` value) and remove its name from
`test_pre_pr_ci_owned_gates.py`: the hook then runs the gate.

## Related Decisions

- ADR-104: placement rules 4, 5, 6, and 9, and the owner's ruling.
- ADR-134: the worker pool that runs the gates.
- ADR-113: the typed evidence that the CI job uploads.
- ADR-049: the pre-PR gates.

## Amendment 2027-01-01: Local Hooks Are Fast Feedback, And CI Is The Gate

### Direction

The owner gave this direction on 2027-01-01. Local hooks are a fast, fail-early
feedback loop for the developer. CI is the strict and authoritative gate. A developer
can always bypass a local hook, so heavy local work adds friction and guarantees
nothing. The direction covers guidance, hook configuration, and the records that
mandate heavy local checks.

### Decision

1. **Each kind of work has one enforcing place, and it is CI.**

   | Work | Local hook | CI |
   |---|---|---|
   | Format and style | Fix the staged files and stage them again | Check, blocking |
   | Lint and type checks | Changed files only | Whole tree or changed-file ratchet, blocking |
   | Secret scan | Staged changes | Each commit in the change, blocking |
   | Unit tests | None by default. At most the affected tests | Full suite, blocking |
   | Integration and end-to-end tests | Never | Blocking |
   | Builds, and Semgrep and CodeQL analysis | Never | Blocking |
   | Dependency audits | Never | They run and report. They do not block a merge yet |

   Here "type checks" means mypy on the changed files. The direction puts it in both
   places, so `python-type-check` stays at pre-push.

2. **Pre-commit reads staged files only and aims at 5 seconds or less.** A fixer runs
   before the checks and stages what it fixed. Four checks are an exception. When a
   memory file is staged, three memory checks read the whole memory index, because an
   entry is right only against the others. Each took under 3 seconds on 2027-01-01.
   `context-output-check` reads each owned context output on every commit, because an
   unrelated commit must not hide drift (issue #5836). Its time limit is 30
   seconds, because a limit of 5 seconds stopped a clean commit on a busy host.
3. **Pre-push holds ref guards and checks of the changed files.** It has 13 jobs on
   2027-01-01, down from 22. `pre_pr.py` is not one of them. It is an on-demand tool
   and the CI job `pre-pr-gates`.
4. **CI assumes that the hooks did not run.** The `hook-replay` job in `pytest.yml` runs
   the real pre-commit hook over the files of a change, so `lefthook.yml` stays the only
   list of those checks. It also scans each commit for secrets. A pull request can still
   edit the hook file, the workflow, or the scanner that checks it. It can also add an
   exception for a secret in `.gitleaks.toml`, in `.gitleaksignore`, or in a
   `gitleaks:allow` comment. This record adds no control for either. The diff shows such a
   change, and a reviewer must read it, but no rule in this record enforces that.
5. **A check leaves a hook only when a named CI job runs it.** If no job does, the same
   change adds it to CI, or the check stays local and the pull request says why. Seven
   gates of `pre_pr.py` left the hook with no CI job, and a person runs them on demand.
   Five read the state of one clone. `Spec Contradiction Check` and `Active Plan
   Closeout Advisory` need a GitHub login to read the open pull request and issue
   states. Neither can block, so a required job does not get a token for them.
6. **Five kinds of job stay local with no CI twin.**
   - Jobs that read the state of one clone: its config, its refs, its worktrees, its
     installed hooks, and its session.
   - The review marker check in `push-ref-policy`. It reads a trailer on the pushed
     commit, and a squash merge drops that commit. No CI job does this check.
   - `additions-advisory` and `bot-cascade-advisory`. They report and block nothing.
   - `commit-message-policy`. A squash merge drops the branch messages. CI checks the
     title and the description that replace them.
   - `workflow-local-run`. It departs from "never run a workflow locally". It now runs
     only for a changed workflow that a pull request into `main` can leave out, such as
     one with a path filter or a schedule. CI cannot prove that workflow before the
     merge. One gap stays: a job that its own `if:` skips on a pull request, in a workflow
     that runs there, runs in neither place.

### Where Each Removed Job Runs Now

| Job that left pre-push on 2027-01-01 | CI owner in `pytest.yml` |
|---|---|
| `pre-pr-validation` | `pre-pr-gates` runs 126 of its 139 gates. Four name another job. Nine have no CI job: `push-ref-policy` and `workflow-local-run` still cover two at pre-push, and seven run only when a person runs `pre_pr.py` (Decision 5) |
| `security-scan` | `semgrep-changed-files`, with the same rules and flags |
| `hook-anchoring-e2e`, `plugin-load-e2e` | `cli-e2e`, with the same marker filter. A local API and a local GitHub server answer the real Claude CLI, so the job needs no login |
| `python-unreachable-statements`, `dash-prohibition` | `pre-pr-gates` |
| `python-unused-arguments` | `count-ratchet-guard` and `pre-pr-gates` |
| `import-boundaries` | `test` and `pre-pr-gates` |
| `python-lint-advisory` | `test` runs the same linter on the changed files, and there it blocks |

The pre-commit jobs `agents-write-targets` and `subprocess-encoding` scanned more than
the staged files. They left that hook, and `pre-pr-gates` runs both checks.

### What This Replaces

- Decision 1 of this record, which kept a gate local below a cost limit. Cost no longer
  decides. Scope does.
- Decision 6, the load wait of `pre_pr.py`, and its slot wait. No hook calls the runner, so the
  waits are removed.
- Decision 7, `already_run_by`. Nothing runs twice in one hook, so the field is removed.
- Three of the five exceptions to ADR-104 rule 3, and its 60 second pre-commit target.
  `workflow-local-run` gets narrower, and `python-type-check` stays.
- ADR-134's growth of the worker time limit under host load.
- ADR-054's pre-push placement of Semgrep, and ADR-071's pre-push placement of the CLI
  end-to-end tests.
- The local gate that ADR-049 required before each pull request, and the pre-push runs
  that ADR-066 and ADR-073 name.
- The earlier re-evaluation triggers about a push that times out and about moving the gate
  that fails most back into the hook. No push runs a gate, so neither can fire.

ADR-104 says that its next amendment first moves two older ones to a successor record.
This amendment does not do that move. It is the home of the new rule, and the edits in
ADR-104 only point here and keep that record at 1000 lines.

ADR-101 stands: the full test suite runs on every pull request and every push to `main`.

### Consequences

- A push no longer fails because the host is busy.
- A failure in a moved check costs a CI round trip. The on-demand commands in
  `.project-toolkit/devops/SHIFT-LEFT.md` give the same answer before a push.
- A branch with no pull request into `main` gets none of the moved checks, and no secret
  scan in CI.
- CI sees a secret only after the push, so the secret is already public. The staged scan is
  the one check before that, and it passes with a notice on a host without `gitleaks`.
  Revoke a pushed secret first, then clean up.
- Pre-commit misses its target on a busy host. Three commits for each class at a load of
  15 to 16 on 8 CPUs had a median of 5.1 seconds for Python and 11.1 seconds for Markdown
  (2027-01-01). No run on an idle host exists.
- CI does more work on each pull request: three more jobs and 87 more gates.
- `cli-e2e` does not test a model answer or the real GitHub server. The hook did, on a
  host with a login. Those runs are now on demand.
- `cli-e2e` needs the pinned Claude and Codex packages from npm, and it runs their code on
  the runner with a read-only token. An npm outage blocks a merge.

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|---|---|---|---|
| Keep the cheap `pre_pr.py` gates in the hook | Earlier signal for some gates | The runner, its workers, and its waits stay in every push | The direction limits a push to fast affected checks, and a bypass skips them |
| Copy each hook check into a CI step | Finer names in the log | Two lists that drift apart | `hook-replay` reads the one list |
| Run affected tests at pre-push | Some failures arrive before CI | On 2026-11-26 test selection still saturated shared hosts (ADR-104) | The direction makes them optional |

### Re-evaluation Triggers

- The p95 of pre-commit passes 5 seconds for a change class on an idle host.
- `hook-replay`, `semgrep-changed-files`, or `cli-e2e` fails for a cause outside the
  change more than twice in a month.
- A defect reaches `main` that a removed local job would have stopped.

### Revert Path

Revert the pull request that adds this amendment. Each removed job returns to
`lefthook.yml` with its cap, and the new CI jobs leave with the same revert. To get the
hooks back and keep the CI jobs, restore only `lefthook.yml` and the tests that pin its
job list, but leave out its `pre-pr-validation` job. The code that let that job skip the
gates of CI is gone, so each push would run all of them. Keep `pytest.yml`, `scripts/ci/`,
and the `semgrep-range` command, because the CI jobs need them.
