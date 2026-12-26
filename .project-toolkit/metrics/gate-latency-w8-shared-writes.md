---
type: metrics
id: gate-latency-w8-shared-writes
title: Paths that the pooled gates of the pre-push hook write, for workstream W8
created: 2026-12-19
status: draft
---

# Paths that the pooled gates write

`pre_pr.py --jobs 8` runs the gates of the pre-push hook in 8 worker
processes. Gates may overlap only when none of them changes what another
reads (`scripts/validation/pre_pr_jobs.py`, module docstring). This record
answers one question for the gates the hook runs: for each path that a gate
writes, is there one writer only, an atomic write, or a lock.

The answer on 2026-12-19: one path had none of the three, the temp root that
two pytest gates shared in two workers. It has a fix and a test (see "The
pytest temp root").
Each other path has one of the three.

## How the paths were found

The tree was `8f8f45aa56` (2026-12-19) on Linux with Python 3.14.8, git
2.55.0, uv 0.14.0, pytest 9.2.0 and mypy 2.4.1. This is local evidence from
one host. The trace files are not in the repository.

- **The gates.** The hook environment (`SKIP_AUTOFIX=1`,
  `AI_AGENTS_PRE_PR_FAST_STAGE_RAN=1`, arguments `--compact --jobs 8`) runs 131 of the rows of `pre_pr_sequence._SEQUENCE` at `8f8f45aa56` (2026-12-19).
- **One gate per process.** A driver imported `pre_pr_sequence` by its bare
  name, set the fetch lock with `pre_pr_jobs.fetches_in_turn`, and called
  `gate.run(repo_root, args)` for one row. That is what a worker does for a
  gate, with one difference: the driver does not call
  `pre_pr_pool_stop.start_worker`, so the trace shows a gate without the
  environment that a worker sets.
  All 131 gates returned a result on 2026-12-19, and the tree was clean after the runs.
- **The trace.** Each driver ran under this command:

  ```text
  # push-lock-historical: syscall trace used for the December 19 measurement.
  strace -f -y -z -qq -s 300 -e trace=openat,open,creat,rename,renameat,renameat2,unlink,unlinkat,mkdir,mkdirat,rmdir,link,linkat,symlink,symlinkat,truncate,ftruncate,flock -o <file> .venv/bin/python <driver> <row>
  ```

  A write is a successful open with a write flag, or a successful rename,
  unlink, mkdir, rmdir, link, symlink or truncate. A second trace of `execve`
  gave the programs that each gate starts.
- **The static search.** The trace of a run that passes cannot show a write
  that needs a failure or a flag. So `git grep -n -E` looked for write calls
  (`write_text`, `write_bytes`, `open` with a write mode, the `tempfile`
  makers, `os.replace`, `rename`, `shutil` copy, move and `rmtree`, `unlink`,
  `mkdir`, `touch`) in the tracked Python files that a gate process loaded or
  that a gate started as a script. It did not follow the imports of those
  started scripts.

## What the trace cannot show

- It is one run on a warm tree in which `origin/main` did not move. A path
  that only a moved remote, a cold cache or a failed gate writes is named
  below from the code, not from the trace.
- `-z` hides the calls that failed. The trace has no `fcntl` record locks and
  no `close`, so it shows when a `flock` is taken and not when it is released.
- Each gate ran outside the pool. The files of the pool itself are named
  below from the code.

## Result by path class

Of the 131 gates, 18 wrote a path other than `/dev/null` on 2026-12-19 at `8f8f45aa56`.

### Paths with two or more writer gates

| Path | Writer gates | Guard |
|---|---|---|
| The state of `git fetch`: `FETCH_HEAD` of the worktree, `objects/maintenance.lock` and `MERGE_RR.lock` of the clone, and `refs/remotes/origin/<branch>` when the remote moved | The gates that refresh the base ref: Python Duplicate Code Detection, Agent and Skill Doc Review, Placeholder Identity, Security Suppressions Diff, Skill Rewrite Evidence (ADR-127), Memory Placement, Route Scenario Coverage | Lock. Each gate process held the file lock from `base_fetch_lock` before its `git fetch` started. Git adds its own lock files for the ref, for maintenance and for rerere |
| `<cache home>/ai-agents/base-fetch-locks/<clone>.lock` | The same gates | It is the lock. The open has no truncate flag and writes no data |
| The uv locks: `<cache home>/uv/.lock`, `<temp>/uv-<hash>.lock`, `.venv/.lock`; and the empty marker `<cache home>/uv/sdists-v11/.git` | The gates that call `uv run --frozen`: Unused Dependency Detection, Git Hook Health (core.hooksPath), Lefthook Installed | Lock. uv takes a shared file lock on its cache and an exclusive one on the environment. It opens the marker with create and no truncate and writes no data |
| `<temp>/pytest-of-<user>/`: a numbered directory, its `.lock`, and the link `pytest-current` | The gates that start pytest: Rule Lossless Fixtures, Always-on Corpus Claims | None for the link at `8f8f45aa56`. Fixed: each worker now has a root of its own, so each path has one writer. See "The pytest temp root" |
| Python bytecode files (`__pycache__/*.pyc`) on a cold tree | Each gate | Atomic write. See "Bytecode files" |

### Paths with one writer gate that other gates list

| Path | Writer gate | Readers |
|---|---|---|
| `.mypy_cache/3.14/` | Mypy Changed Files (ratchet) | Unused Dependency Detection reads the `.gitignore` of each cache directory and opens nothing below it. Doc Accuracy Same-PR (advisory) lists directory names with `Path.glob` and opens no file there; the glob of the standard library passes over a name that is gone |
| `.pytest_cache/v/cache/nodeids` | Always-on Corpus Claims | The same two gates, in the same way. Rule Lossless Fixtures passes `-p no:cacheprovider` |
| The npm cache and its logs under `~/.npm` | Markdown Linting, through `npx` | No other gate |
| `index.lock` in the git directory of each other worktree of the clone | Serena Memory Worktree Scope (advisory), through `git status` in each worktree | No other gate wrote an index. The lock file is git's own. This gate and its file are as they were before this branch |

No gate wrote `.ruff_cache`: Unused Argument Detection passes `--no-cache`.

### Names that one process owns

A `tempfile` directory or file has a new name for each call, so it has one
writer. The trace has these: `jscpd-gate-*` (Python Duplicate Code
Detection), `deptry-*` and a uv build directory (Unused Dependency
Detection), a scratch index named by `GIT_INDEX_FILE` (Index Line Endings),
`same-pr-*` (Doc Accuracy Same-PR), `pytest-head-guard-<uuid>.log` (the
pytest gates), and the semaphores of `multiprocessing` (Legacy .agents Write
Targets).

### Bytecode files

On the warm tree no gate wrote a `.pyc` file in the repository. For the cold
case, one gate ran with an empty `PYTHONPYCACHEPREFIX` directory: it wrote 346 `.pyc` files on 2026-12-19, each one as an exclusive create of `<name>.pyc.<id>` and a rename onto the final name, and it opened no final `.pyc` name for writing.
That is `importlib._bootstrap_external._write_atomic`. A reader finds the
old file or the new file. This holds for any two Python processes, so the
serial run has the same exposure when a gate starts a child Python.

### The pytest temp root

With no root of its own, pytest uses `<temp>/pytest-of-<user>`. The numbered
directory is an exclusive `mkdir` that pytest tries again with the next
number, and its `.lock` is an exclusive create. The link `pytest-current` is
different: pytest removes and makes it with no lock, and at the end of a run
`_pytest.pathlib.cleanup_dead_symlinks` unlinks a dead link with no lock. A
run that loses that race ends with `FileNotFoundError` and exit 1. Issue
#7288 records the failure for the nested runs of the mutation tests.

A probe started the pytest commands of the two gates 8 at a time, 25 times: 1 of 200 runs exited 1 with `FileNotFoundError` on `pytest-current` (2026-12-19, tree `8f8f45aa56`, pytest 9.2.0).
The same probe with `PYTEST_DEBUG_TEMPROOT` set to a directory for each run, 8 at a time, 50 times: 0 of 400 runs exited non-zero (2026-12-19, tree `8f8f45aa56`).

A failed gate blocks the push. So each worker now sets
`PYTEST_DEBUG_TEMPROOT` to a directory of its own in the pool directory when
it starts (`pre_pr_pool_stop.own_pytest_root`). pytest reads that variable
for the root of its temp directories, so each pytest that a gate of the
worker starts works under that directory. A worker runs one gate at a time,
so the root has one pytest run at a time. The pool directory goes at the end
of the run, and the roots go with it.
`tests/validation/test_pre_pr_pool_pytest_root.py` runs a gate that starts
pytest in a worker of a real pool. It fails when the gate leaves a
`pytest-of-<user>` directory in the temp directory. The same gate in the
caller is the control: it makes that directory.
The two gates of the hook obey the variable: with it set, a trace of each of the 2 gates on 2026-12-19 at `8f8f45aa56` has 0 calls that name `<temp>/pytest-of-<user>`, and the listing of that directory was equal before and after.

Three cases keep the shared root, as before this branch: a serial run, a gate
that the caller runs after its worker had no result, and a pytest run of
another session of the same user. In the first two, one process runs one gate
at a time, so the pool adds no second writer there. The third is not a
property of the pool. This record names it and changes nothing for it.

### The static search

The search found 104 call sites in 43 files on 2026-12-19 at `8f8f45aa56`. A read of each site gave these classes:

| Class | Sites on 2026-12-19 | What it means |
|---|---|---|
| Needs a flag that no gate passes | 40 on 2026-12-19 | A baseline or generated file that only `--update`, `--update-baseline`, `--write-baseline`, `--tighten`, `--init`, `--prune` or `--output` writes |
| Not called from a gate | 36 on 2026-12-19 | Of these, 13 on 2026-12-19 are text in a docstring or a comment, not a call |
| A gate reaches it with its default arguments | 14 on 2026-12-19 | Of these, 13 on 2026-12-19 write in a `tempfile` directory of the process, and 1 is the `mkdir` of the fetch-lock directory, with `exist_ok` |
| Files of the pool | 11 on 2026-12-19 | See "What a worker adds" |
| Needs a CI variable | 3 on 2026-12-19 | `GITHUB_OUTPUT` or `GITHUB_STEP_SUMMARY` |

The read is by inspection. It did not run each branch.

## What a worker adds

- **Pool files.** One run makes one `tempfile` directory with the prefix
  `pre-pr-`. The standard error file and the child record of a gate carry the
  number of its submission to the pool (`<number>.stderr`,
  `<number>.children`), so each has one writer. The pytest root of a worker has the pid of the worker in its name.
  A stop renames the directory with the suffix `.gone` and removes that tree. `pool_directory` and a worker before its
  hard exit remove it again when it has the owner of the pool directory (`pre_pr_pool_stop.py`). ADR-134 lists the limits.
- **The fetch lock.** A worker sets it when it adopts the state of the caller
  (`pre_pr_jobs.adopt_base_ref_state`). The lock belongs to the gate process:
  a script that a gate starts and that fetches by itself would not hold it.
  The trace has no such fetch: each of the 7 fetches on 2026-12-19 came from the gate process, after the lock.
  Two more gates can fetch and did not in the trace: `ADR Lifecycle
  Frontmatter (ratchet)` (`check_adr_lifecycle.py`) and `NL Structural Debt
  Ratchet` (`nl_debt_ceiling.py`). Each calls
  `checks_common._refresh_remote_base` in the gate process, so each takes the
  same lock.
- **A fetch with no lock.** After `base_fetch_lock.WAIT_SECONDS` a fetch runs
  without the lock and prints a note. When the caller cannot compute the
  state, a worker sets no lock (`pre_pr_pool._computed`). Git's own lock then
  decides: one fetch moves the ref and another can end with `cannot lock
  ref`, which is a failed fetch and not a torn ref. Two such fetches can also
  write `FETCH_HEAD` together. No gate opened that file to read it in the
  trace, and `git grep -n FETCH_HEAD -- scripts/validation build/scripts` at `8f8f45aa56` (2026-12-19) finds one docstring line and no reader.
  The row for this path is in `.agents/governance/FAIL-OPEN-INVENTORY.md`.
- **A ref that moves in a run.** The caller fetches before the pool opens.
  When the remote moves after that, a later fetch moves
  `refs/remotes/origin/<branch>` with git's lock file and a rename, so a
  reader finds the old value or the new one. The serial run has the same
  exposure, because each gate that fetches moves the ref too.

## Tests that hold the guards

- The fetch lock: `tests/validation/test_base_fetch_lock.py`,
  `tests/validation/test_base_fetch_lock_race.py`,
  `tests/validation/test_pre_pr_jobs_fetch_turn.py` and
  `tests/validation/test_pre_pr_jobs_fetch_turn_pool.py`.
- The pytest temp root: `tests/validation/test_pre_pr_pool_pytest_root.py`.
- The rule that autofix and `Generated Artifact Staleness` keep a run serial:
  `tests/validation/test_pre_pr_jobs_worker_count.py`.

The locks and atomic writes of git, uv, npm and CPython have no test here.
