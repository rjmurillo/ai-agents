# ADR-133 claims ledger, 2026-12-20

Claims in `.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md`.

Commands ran on 2026-12-20 in the working tree on top of head `d7b3cef956` (2026-12-20), with the ADR, this ledger and one row of `.agents/governance/FAIL-OPEN-INVENTORY.md` uncommitted. Every row ran again after round 1 of the `adr-review` debate changed the ADR text, and the rows below the cap rows are new in that pass.

| Claim | Kind | Command | Result |
|---|---|---|---|
| The pre-push job `pre-pr-validation` runs `pre_pr.py --compact --jobs 8` | behavior | `grep -c 'run: uv run --frozen python scripts/validation/pre_pr.py --compact --jobs 8' lefthook.yml` | VERIFIED: 1 |
| W8 asks for a pre-push p95 at or under 120 s over 20 runs | quote | `grep -c '120 s over 20 runs' .project-toolkit/metrics/gate-latency-w8.md` | VERIFIED: 1 |
| At `aed1e67cad` the job took 223.5 s with one process and 33.0 s with 8 workers | count | `python3 -c "import json;d=json.load(open('.project-toolkit/metrics/gate-latency-w8/validation-aed1e67cad.json'));w=d['worker_comparison'];print(d['commit'][:10],w['serial']['wall_seconds'],w['parallel']['wall_seconds'],w['worker_pool']['workers'],d['dates_utc']['worker_comparison'])"` | VERIFIED: aed1e67cad 223.5 33.0 8 2026-12-20 |
| The job is 80% or more of the summed job times of the serial arm in each sample of the stage record | count | `grep '^\| `pre-pr-validation` \|' .project-toolkit/metrics/gate-latency-w8-stages.md \| cut -d'\|' -f4 \| tr -d ' ' \| tr '\n' ' '` | VERIFIED: 81% 80% 83% |
| ADR-104 sets a pre-push target of "300s per push" | quote | `grep -c '\| pre-push \| .* \| 300s per push \|' .project-toolkit/architecture/ADR-104-gate-tier-placement-and-budgets.md` | VERIFIED: 1 |
| ADR-086 Decision item 2 says Lefthook owns job scheduling, filters, groups and order, and outer job timeouts | quote | `grep -n -A3 '^2\. Lefthook owns job scheduling, filters, groups and order' .project-toolkit/architecture/ADR-086-lefthook-local-hook-orchestration.md \| grep -c 'outer job timeouts'` | VERIFIED: 1 |
| ADR-086 item 7 keeps repository policy in Python | quote | `grep -c '^7\. Repository policy stays in Python' .project-toolkit/architecture/ADR-086-lefthook-local-hook-orchestration.md` | VERIFIED: 1 |
| ADR-086 Context lists "parallel execution" among work that repository code owned | quote | `grep -c 'selection, ordering, parallel execution' .project-toolkit/architecture/ADR-086-lefthook-local-hook-orchestration.md` | VERIFIED: 1 |
| ADR-049 created the validator `scripts/validation/pre_pr.py` | quote | `grep -c 'Create the pre-PR validator, shipped as `scripts/validation/pre_pr.py`' .project-toolkit/architecture/ADR-049-pre-pr-validation-gates.md` | VERIFIED: 1 |
| A run without `SKIP_AUTOFIX=1` stays serial (`requested_jobs`) | behavior | `grep -c 'if jobs > 1 and os.environ.get("SKIP_AUTOFIX") != "1":' scripts/validation/pre_pr_jobs.py` | VERIFIED: 1 |
| `REWRITES_THE_TREE` names one gate, Generated Artifact Staleness | behavior | `grep '^REWRITES_THE_TREE' scripts/validation/pre_pr_jobs.py` | VERIFIED: REWRITES_THE_TREE = frozenset({"Generated Artifact Staleness"}) |
| The hook defers Generated Artifact Staleness to CI | behavior | `grep -c 'owns (Count Ratchets, Generated Artifact Staleness) are skipped' lefthook.yml` | VERIFIED: 1 |
| The hook sets `SKIP_AUTOFIX=1` for the job | behavior | `grep -A3 'pre_pr.py --compact --jobs 8' lefthook.yml \| grep -c 'SKIP_AUTOFIX: "1"'` | VERIFIED: 1 |
| The writers test states its own gap | quote | `grep -c 'Limit: it sees a command word in a gate module' tests/validation/test_pre_pr_jobs_writers.py` | VERIFIED: 1 |
| The pool deadline is 210 s | count | `grep '^POOL_SECONDS' scripts/validation/pre_pr_pool_deadline.py` | VERIFIED: POOL_SECONDS = 210.0 |
| The fetch lock wait is 30 s | count | `grep '^WAIT_SECONDS' scripts/validation/base_fetch_lock.py` | VERIFIED: WAIT_SECONDS = 30.0 |
| The FAIL-OPEN inventory has a row for `base_fetch_lock.py` | path | `grep -c '^\| `base_fetch_lock.py` \| `one_fetch_at_a_time` \|' .agents/governance/FAIL-OPEN-INVENTORY.md` | VERIFIED: 1 |
| The pool starts only where `/proc` gives a child list and a start time | behavior | `grep -c 'if not can_track():' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| The pool needs the POSIX main thread | behavior | `grep -c 'if os.name != "posix" or threading.current_thread() is not threading.main_thread():' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| Workers start with `spawn` | behavior | `grep -c 'multiprocessing.get_context("spawn")' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| A gate with no worker result runs in the caller after the recorded children are stopped | behavior | `grep -c 'stop_recorded(self._stderr.with_suffix(".children"))' scripts/validation/pre_pr_pooled_gate.py` | VERIFIED: 1 |
| The gate table holds 138 rows at `e9cd3daffa` | count | `git show e9cd3daffa:scripts/validation/pre_pr_sequence.py \| grep -c '_Gate('` | VERIFIED: 138 |
| `e9cd3daffa` is dated 2026-12-20 UTC | behavior | `TZ=UTC git log -1 --date=format-local:%Y-%m-%d --format=%cd e9cd3daffa` | VERIFIED: 2026-12-20 |
| The lefthook job cap is 77 | count | `grep -c '77' tests/validation/test_validator_count_cap.py \| awk '{print ($1>0)?"present":"absent"}'` | VERIFIED: present |
| `HeldOutput` redirects `sys.stdout` for the process | behavior | `grep -c 'contextlib.redirect_stdout(self._buffer)' scripts/validation/pre_pr_held_output.py` | VERIFIED: 1 |
| A worker redirects file descriptors with `os.dup2` | behavior | `grep -c 'os.dup2(' scripts/validation/pre_pr_pool_worker.py` | VERIFIED: 2 |
| `checks_common` holds a module-level base-ref cache | behavior | `grep -c '^_gh_pr_base_cache: dict' scripts/validation/checks_common.py` | VERIFIED: 1 |
| Worker count trials: 27.7 s for 8, 24.1 s for 12, 22.5 s for 16 in round 1 at `5c18e32cf5` on 2026-12-15 | count | `grep -E '^\\| (8\|12\|16) \\|' .project-toolkit/metrics/gate-latency-w8-proofs.md \| cut -d'\|' -f2,3 \| tr -d ' ' \| tr '\n' ' '` | VERIFIED: 8\|27.7 12\|24.1 16\|22.5 |
| The change adds 9 modules under `scripts/validation/` at `d7b3cef956` (2026-12-20) | count | `git diff --name-status origin/main...d7b3cef956 -- scripts/validation \| grep -c '^A'` | VERIFIED: 9 |
| No other ADR names the gate pool of `pre_pr.py` (whole `.project-toolkit/architecture` tree; the one `worker pool` hit is about pytest xdist) | absence | `git grep -l -E 'pre_pr_pool\|pre_pr\.py.*--jobs\|gate worker\|ProcessPoolExecutor' -- .project-toolkit/architecture ':!.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md' ':!.project-toolkit/architecture/README.md' \| wc -l` and `git grep -n -E 'worker pool' -- .project-toolkit/architecture ':!.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md' ':!.project-toolkit/architecture/README.md' \| cut -c1-140` | VERIFIED: 0, and `.project-toolkit/architecture/ADR-104-gate-tier-placement-and-budgets.md:714:- Local pushes no longer spawn pytest controllers or xdist work` |
| ADR-133 is the highest ADR number in use: with this file present the helper prints the next free number, 134 | behavior | `python3 scripts/validation/check_adr_uniqueness.py --print-next` | VERIFIED: 134 |
| The gate cap is 138 and the lefthook job cap is 77 | count | `grep -E '^(PRE_PR_GATE_CAP\|LEFTHOOK_JOB_CAP) = ' tests/validation/test_validator_count_cap.py \| tr '\n' ' '` | VERIFIED: PRE_PR_GATE_CAP = 138 LEFTHOOK_JOB_CAP = 77 |
| The equivalence test states the known child-output difference | quote | `grep -c 'One difference is known and is not covered here' tests/validation/test_pre_pr_jobs_equivalence.py` | VERIFIED: 1 |
| A worker can print the base-ref note again when the caller's query failed | quote | `grep -c 'each such worker prints the note, where the serial run' scripts/validation/pre_pr_jobs.py` | VERIFIED: 1 |
| The runner holds the worker count to the CPUs | behavior | `grep -c 'return min(jobs, os.process_cpu_count() or 1)' scripts/validation/pre_pr_jobs.py` | VERIFIED: 1 |
| Each start of a gate has an alarm of at most 30 s | behavior | `grep -E '^START_SECONDS\|limit = min\(START_SECONDS' scripts/validation/pre_pr_pool_deadline.py \| tr -s ' ' \| tr '\n' ';'` | VERIFIED: START_SECONDS = 30.0; limit = min(START_SECONDS, self._end - start); |
| A shutdown past the deadline with every gate settled prints a note and is not a failure | behavior | `grep -c 'stopped workers that had no gate left after a wait of' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| A fetch also runs without the lock when the lock file cannot be opened or locked | quote | `grep -c 'lock file cannot be opened or locked, the fetch runs without the lock' scripts/validation/base_fetch_lock.py` | VERIFIED: 1 |
| A worker with no state from the caller takes no fetch lock and a note says so | behavior | `grep -c 'and its fetches take no fetch lock' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| `--jobs` defaults to 1, so a direct run is serial | behavior | `grep -A2 '"--jobs",' scripts/validation/pre_pr.py \| grep -c 'default=1,'` | VERIFIED: 1 |
| No workflow under `.github` passes `--jobs` to `pre_pr.py` | absence | `git grep -l -e 'pre_pr.py.*--jobs' -- .github \| wc -l` | VERIFIED: 0 |
| `worker_pool` in the summary JSON comes from `PoolUse.summary` | behavior | `grep -c 'Return the ``worker_pool`` object of the summary JSON' scripts/validation/pre_pr_jobs.py` | VERIFIED: 1 |
| A gate child runs in a session of its own and does not end with its worker | quote | `grep -c '(``subprocess_runner._run_in_group``), so it does not end with its worker' scripts/validation/pre_pr_pool_children.py` | VERIFIED: 1 |
| The stage record is dated 2026-12-18 | quote | `grep -c 'On 2026-12-18 UTC' .project-toolkit/metrics/gate-latency-w8-stages.md \| awk '{print ($1>0)?"present":"absent"}'` | VERIFIED: present |
| At `bd57d1fac5` the job took 139.8 s in one process and 27.2 s with 8 workers, at loads 10.43 and 2.09 | count | `grep -E '^\\| (One process\|8 workers) \\|' .project-toolkit/metrics/gate-latency-w8-proofs.md \| tr -s ' ' \| tr '\n' ';'` | VERIFIED: \| One process \| 0 \| 139.8 \| 10.43 \| 137 \|;\| 8 workers \| 0 \| 27.2 \| 2.09 \| 137 \|; |
| The second comparison started at loads 22.88 and 21.59, with 23 and 11 running tasks | count | `python3 -c "import json;w=json.load(open('.project-toolkit/metrics/gate-latency-w8/validation-aed1e67cad.json'))['worker_comparison'];print(w['serial']['load_1m_at_start'],w['serial']['running_tasks_at_start'],w['parallel']['load_1m_at_start'],w['parallel']['running_tasks_at_start'])"` | VERIFIED: 22.88 23 21.59 11 |
| The measurement host has 48 CPUs | quote | `grep -c 'This host has 48 CPUs' .project-toolkit/metrics/gate-latency-w8.md` | VERIFIED: 1 |
| The method says figures do not describe a host with fewer than 8 CPUs | quote | `grep -c 'fewer than 8 CPUs runs fewer workers, and these figures do not describe it' .project-toolkit/metrics/gate-latency-w8.md` | VERIFIED: 1 |
| ADR-104 says the job "carries its own 240s cap" | quote | `grep -c 'through `_run_command` and carries its own 240s cap' .project-toolkit/architecture/ADR-104-gate-tier-placement-and-budgets.md` | VERIFIED: 1 |
| The job declares `PRE_PR_OUTER_CAP_SECONDS` 240 and a Lefthook timeout of 9m | behavior | `grep -E 'PRE_PR_OUTER_CAP_SECONDS: "240"\|timeout: 9m' lefthook.yml \| tr -s ' ' \| tr '\n' ';'` | VERIFIED: timeout: 9m; PRE_PR_OUTER_CAP_SECONDS: "240"; |
| The `timeout: 9m` line is the line before the `pre_pr.py` run line | behavior | `grep -B1 'pre_pr.py --compact --jobs 8' lefthook.yml \| grep -c 'timeout: 9m'` | VERIFIED: 1 |
| The slot wait is at most 60 s of a 540 s Lefthook timeout | behavior | `python3 -c "import sys;sys.path.insert(0,'scripts/validation');import pre_pr_headroom as h;print(h.LEFTHOOK_TIMEOUT_SECONDS,h.VALIDATION_RESERVE_SECONDS,h.HEADROOM_WAIT_SECONDS)"` | VERIFIED: 540 480 60 |
| ADR-086 Decision item 9 asks for an inner timeout shorter than Lefthook's outer job timeout | quote | `grep -A1 '^9\. Each Python subprocess invocation receives an inner timeout shorter than' .project-toolkit/architecture/ADR-086-lefthook-local-hook-orchestration.md \| tr -s ' ' \| tr '\n' ' '` | VERIFIED: 9. Each Python subprocess invocation receives an inner timeout shorter than Lefthook's outer job timeout. Exit code 3 and captured diagnostics are |
| ADR-086 calls `lefthook.yml` "the outer kill boundary for the whole job" | quote | `grep -c 'provides the outer kill boundary for the whole job' .project-toolkit/architecture/ADR-086-lefthook-local-hook-orchestration.md` | VERIFIED: 1 |
| The pool test checks `POOL_SECONDS` against both budgets | behavior | `grep -c -E 'needed = pre_pr_pool_deadline.POOL_SECONDS \+ _CLEANUP_RESERVE_SECONDS\|host = pre_pr_headroom.HEADROOM_WAIT_SECONDS \+ needed\|host <= pre_pr_headroom.LEFTHOOK_TIMEOUT_SECONDS,' tests/validation/test_pre_pr_pool_lost.py` | VERIFIED: 3 |
| The CI parity gates fail on a failed fetch | behavior | `grep -A2 'if refresh_error:' scripts/validation/checks_ci_parity.py \| grep -c 'raise BaseRefUnavailable'` | VERIFIED: 1 |
| The count ratchets refuse a failed fetch | behavior | `grep -c 'refusing to evaluate a stale base' scripts/validation/checks_ratchet.py` | VERIFIED: 1 |
| The build-script gates warn and go on with the local ref | behavior | `grep -c '); continuing with the local ref\.' scripts/validation/checks_common.py` | VERIFIED: 1 |
| `nl_debt_ceiling` warns and goes on with the local ref | behavior | `grep -c 'continuing with the local ref, which may be stale' scripts/validation/nl_debt_ceiling.py` | VERIFIED: 1 |
| `check_adr_lifecycle` ignores the result of the fetch | behavior | `grep -c '^    _refresh_remote_base(base_ref, repo_root)$' scripts/validation/check_adr_lifecycle.py` | VERIFIED: 1 |
| The temporary worktree check examined 3,138 entries in one process and 3,141 with workers | quote | `grep -c 'check examined 3,138 entries in one process and 3,141 with workers' .project-toolkit/metrics/gate-latency-w8-proofs.md` | VERIFIED: 1 |
| Both runs at `bd57d1fac5` had identical states, reasons and finding counts | quote | `grep -c 'order with identical states, reasons and finding counts' .project-toolkit/metrics/gate-latency-w8-proofs.md` | VERIFIED: 1 |
| A worker sets `PYTEST_DEBUG_TEMPROOT` and `SKIP_AUTOFIX=1` for itself | behavior | `grep -E 'os.environ\[(PYTEST_ROOT_ENV\|"SKIP_AUTOFIX")\] = ' scripts/validation/pre_pr_pool_stop.py \| tr -s ' ' \| tr '\n' ';'` | VERIFIED: os.environ[PYTEST_ROOT_ENV] = str(root); os.environ["SKIP_AUTOFIX"] = "1"; |
| The pool starts only on POSIX and in the main thread | behavior | `grep -c 'if os.name != "posix" or threading.current_thread() is not threading.main_thread():' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| The trace files of the shared-writes record are not in the repository | quote | `grep -c 'The trace files are not in the repository' .project-toolkit/metrics/gate-latency-w8-shared-writes.md` | VERIFIED: 1 |
| The 9 added modules by name | path | `git diff --name-status origin/main...d7b3cef956 -- scripts/validation \| grep '^A' \| cut -f2 \| xargs -n1 basename \| tr '\n' ' '` | VERIFIED: base_fetch_lock.py pre_pr_jobs.py pre_pr_pool.py pre_pr_pool_children.py pre_pr_pool_deadline.py pre_pr_pool_debug.py pre_pr_pool_stop.py pre_pr_pool_worker.py pre_pr_pooled_gate.py |
| The pool directory comes from `tempfile.TemporaryDirectory` | behavior | `grep -c 'tempfile.TemporaryDirectory(prefix="pre-pr-", ignore_cleanup_errors=True)' scripts/validation/pre_pr_pool.py` | VERIFIED: 1 |
| The fetch lock file opens with `O_NOFOLLOW` and mode `0600` | behavior | `grep -E 'O_NOFOLLOW", 0\)\|os.open\(path, flags, 0o600\)' scripts/validation/base_fetch_lock.py \| tr -s ' ' \| tr '\n' ';'` | VERIFIED: flags = os.O_RDWR \| os.O_CREAT \| getattr(os, "O_NOFOLLOW", 0); descriptor = os.open(path, flags, 0o600); |
| The start time check narrows the pid race and does not close it | quote | `grep -c 'to a later process; it does not close it' scripts/validation/pre_pr_pool_children.py` | VERIFIED: 1 |
| The lock module makes the lock directory and has no owner or mode check | absence | `echo "mkdir $(grep -c 'path.parent.mkdir(parents=True, exist_ok=True)' scripts/validation/base_fetch_lock.py), checks $(grep -c -E 'st_mode\|st_uid\|chmod\|os\.stat\|lstat' scripts/validation/base_fetch_lock.py)"` | VERIFIED: mkdir 1, checks 0 |
| The paired method starts a run at a 1-minute load under 16.0 | quote | `grep -c 'under 16.0, one third of the CPUs' .project-toolkit/metrics/gate-latency-w8.md` | VERIFIED: 1 |
| The count cap test and the `base_fetch_lock.py` inventory row are new against main | path | `echo "$(git diff --name-status origin/main -- tests/validation/test_validator_count_cap.py \| cut -f1) $(git diff origin/main -- .agents/governance/FAIL-OPEN-INVENTORY.md \| grep -c '^+\| `base_fetch_lock.py`')"` | VERIFIED: A 1 |
| The one-process time passed 120 s in both comparisons | count | `python3 -c "print(139.8 > 120, 223.5 > 120)"` | VERIFIED: True True |

## Exit gates

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: every row above, on 2026-12-20 |
| Documentation accuracy (behavioral, one Sonnet seat) | 8 findings on 2026-12-20, all applied to the record: equivalence wording, what the deadline covers, the start alarm, what a worker inherits, shared writes, the `will run` wording, the stalled-gate note, the CPU cap and the lock cases |
| Self-consistency | VERIFIED on 2026-12-20: Decision items 1 to 8 against each other and against Consequences, and again after the edits of debate round 1. That pass narrowed driver 2 to a run of the workers, because Negative states a caller-run gate with no limit |
| Refuting seat (`analyst`, Haiku) | 1 factual finding on 2026-12-20: the row for the ADR number said "next free" while the file existed. The row is reworded. 3 rows that need git were UNAVAILABLE to the seat, which has no shell |
| ADR review hand-off | `.project-toolkit/critique/ADR-133-debate-log.md`: consensus in round 2 on 2026-12-20 |
