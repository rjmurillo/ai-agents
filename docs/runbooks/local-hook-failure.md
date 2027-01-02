# Local hook or pre-push failure

Lefthook runs the pre-commit, commit-msg, pre-merge-commit, and pre-push gates
defined in [lefthook.yml](../../lefthook.yml). This runbook covers a commit or
push that a hook blocks.

## Symptom

- `git commit` or `git push` fails, and the output ends with a block that names
  the hook, each failed job, and a rerun command.
  `scripts/validation/lefthook_failure_report.py` prints that block.
- Every git command fails with `fatal: this operation must be run in a work tree`.
- Git reports a bad line in `packed-refs`.
- The hook does not run at all.
- Local `pytest` runs (or on-demand `git_hook_policy.py pytest`) skip PowerShell
  tests, and the skip reason names `DOTNET_ROOT`. A checkout from before the
  issue #7812 fix fails those tests instead, also on a clean `main`, with
  `PowerShell parser exited 150`.
- `assess.py` reports `PowerShell did not start: the .NET host behind`.
- The pre-push `workflow-local-run` job fails with this error, while
  `docker info` exits 0:
  `failed to connect to the docker API at unix:///var/run/docker.sock`

## Confirm

Check the hook install and the repository state. These commands only read state:

```bash
uv run --frozen lefthook check-install
uv run --frozen python scripts/validation/check_git_hook_health.py
uv run --frozen python scripts/validation/check_repo_health.py
```

A healthy checkout prints `4 of 4 found` from the hook health check and
`none set true` from the repository health check.

If PowerShell tests fail, these checks can pass while `pwsh` still cannot
start. Run the `pwsh` check under Recover as well.

## Recover

**A job failed.** Read the job output above the summary block. It names the file,
line, and finding. Fix the cause, then run the rerun command from the summary
block. It reruns only that job. For a pre-push job the command pipes the pushed
ref lines into the runner, in this shape:

```bash
printf '%s\n' '<ref lines>' | python3 scripts/validation/lefthook_runner.py run pre-push --job <job name> origin <remote url>
```

Copy the exact line from your output instead of typing it.

CI runs the full gates after the push. To run them on demand first:

```bash
uv run python scripts/validation/pre_pr.py
```

**A commit stops with `conflict while merging unstaged changes`.** You staged only
part of a file, and a fixer changed lines next to the part you did not stage. Stage the
whole file with `git add <file>` and commit again. To keep the parts apart, run the
fixer on the file first (`uv run --frozen --extra dev ruff format <file>`), then stage
the part you want.

**The hooks are missing or stale.** Reinstall them:

```bash
uv run --frozen lefthook install --reset-hooks-path
uv run --frozen lefthook check-install
```

**Git says the repository is bare.** Something set `core.bare = true` in a git
config scope. Run `check_repo_health.py` from the Confirm step and apply the
repair it prints. It names the scope that holds the bad value. The plain
`git config core.bare false` writes only the local config, so it cannot clear a
worktree, global, or system value. See
[GOTCHAS.md](../../.agents/governance/GOTCHAS.md) for the background.

**`packed-refs` has blank lines.** This step writes. `repair_packed_refs.py`
rewrites `packed-refs` to drop blank lines and has no dry-run flag. Its only
option is `--path`. Copy the file first, from the repository root:

```bash
cp "$(git rev-parse --git-common-dir)/packed-refs" "$(git rev-parse --git-common-dir)/packed-refs.manual-backup"
uv run --frozen python scripts/maintenance/repair_packed_refs.py
```

The script also writes its own `packed-refs.before-repair` copy beside the file
and verifies refs after the rewrite. See
[Git packed-refs blank-line repair](../troubleshooting-packed-refs.md).

**PowerShell tests fail because `pwsh` cannot start.** This is a machine
fault, not a code fault. Check it before you debug the tests:

```bash
which -a pwsh
pwsh -NoProfile -Command '$PSVersionTable.PSVersion.ToString()'; echo "exit=$?"
```

A healthy `pwsh` prints a version and `exit=0`. One known cause is the .NET
global tool shim at `~/.dotnet/tools/pwsh`. It comes from
`dotnet tool install -g PowerShell` and can sit first on `PATH`.

On 2026-11-24 a Linux workstation showed this case:

- `which -a pwsh` listed `~/.dotnet/tools/pwsh` first and `/snap/bin/pwsh` second.
- The shim (PowerShell 7.6.10) printed `You must install or update .NET` and
  exited 150. It asked for `Microsoft.NETCore.App` 10.0.0.
- `/snap/bin/pwsh` worked and reported 7.7.0.
- `dotnet --list-runtimes` listed 10.0.x runtimes under `~/.dotnet/shared`.
  The runtime was installed, but the shim did not look there.
- With `DOTNET_ROOT` unset, the shim searched `/usr/share/dotnet`. That folder
  held only 9.0.13. `COREHOST_TRACE=1` showed
  `Using dotnet root path [/usr/share/dotnet]`.

At commit 161cf5abd3 (2026-11-24) the failed run had 85 failed, 113 passed,
and 1 skipped across five files (counts at 161cf5abd3, 2026-11-24):

| File | Failed |
|---|---|
| `tests/skills/code-qualities-assessment/test_powershell_coupling.py` | 79 |
| `tests/skills/code-qualities-assessment/test_powershell_pwsh_launch.py` | 3 |
| `tests/build_scripts/test_generate_hooks_runtime_contract.py` | 1 |
| `tests/skills/github/test_check_github_transport.py` | 1 |
| `tests/skills/skill-bootstrap/test_runtime_contract.py` | 1 |

Each of the 85 failures came from the shim exit. Either prefix below made all
five files pass with 198 passed and 1 skipped at commit 161cf5abd3 (2026-11-24):

```bash
PWSH_TESTS=(
  tests/skills/code-qualities-assessment/test_powershell_coupling.py
  tests/skills/code-qualities-assessment/test_powershell_pwsh_launch.py
  tests/build_scripts/test_generate_hooks_runtime_contract.py
  tests/skills/github/test_check_github_transport.py
  tests/skills/skill-bootstrap/test_runtime_contract.py
)
PATH="/snap/bin:$PATH" uv run pytest "${PWSH_TESTS[@]}"
DOTNET_ROOT="$HOME/.dotnet" uv run pytest "${PWSH_TESTS[@]}"
```

The owner reported that a pre-push `python-tests` failure on 2026-11-24 cleared
with the `PATH` prefix below, and every hook passed. The prefix does not skip
any hook, so it is not a hook bypass. It does put `/snap/bin` first for every
command the hooks run, not only `pwsh`. On 2026-11-24 it also moved `dotnet` to
`/snap/bin/dotnet`, while `uv`, `python3`, and `git` resolved as before. Run
`ls /snap/bin` to see what else the prefix can shadow on your machine:

```bash
PATH="/snap/bin:$PATH" git push
```

The lasting fix is a machine change, and the machine owner picks it. Only the
two `pytest` prefixes above and the `~/.zshenv` fix below were measured. That
fix exports `DOTNET_ROOT` so the shim finds the runtimes it already has. The
`export` matters: without it, child processes such as the shim do not see the
value. These other changes were not tested:

- Put `/snap/bin` before `~/.dotnet/tools` on `PATH` in the shell profile.
- Remove the shim with `dotnet tool uninstall -g PowerShell`. Other tools that
  call `~/.dotnet/tools/pwsh` by full path would then break.
- Install the .NET 10 runtime where the shim looks (`/usr/share/dotnet`), for
  example from the system package manager.

**Set `DOTNET_ROOT` where non-interactive shells read it.** Agent shells and
hook subprocesses are not interactive. Zsh reads `~/.zshrc` only for
interactive shells. Bash reads `~/.bashrc` only for interactive shells too.
A `DOTNET_ROOT` export in either file can miss these shells.

On 2026-11-25 a Linux workstation with login shell zsh showed this case:

- `~/.zshrc` and `~/.bashrc` both exported `DOTNET_ROOT`.
- `zsh -i -c` printed `$HOME/.dotnet` for `DOTNET_ROOT`.
- `zsh -c` printed an empty value, so the shim exited 150.
- A bulk `pytest -n 32` run with `DOTNET_ROOT` unset had 86 failed, 77665
  passed, and 154 skipped (commit 792f6febd3, 2026-11-25). 85 failures were
  the five files above. The 86th was a path artifact, not .NET: a
  `codeql-scan` test checked for `pwsh` in text holding the checkout path.
  The branch name held `pwsh`. That test now masks the paths first.

The fix that worked was one line appended to `~/.zshenv`. Zsh reads that file
for every shell, interactive or not:

```bash
export DOTNET_ROOT="$HOME/.dotnet"
```

After that change on 2026-11-25, every measure below passed:

- `zsh -c` printed `$HOME/.dotnet`, and the shim printed 7.6.10.
- The 85 failed test IDs passed when rerun under `zsh -c`.
- The bulk run had 77775 passed, 129 skipped, and only the path artifact
  failed (commit 792f6febd3, 2026-11-25).

**Bash still has a gap.** Bash started from a zsh parent inherits the export
and works. Bash started without it does not. `bash -c` reads no startup file
unless `BASH_ENV` names one, and `BASH_ENV` was empty here. The 2026-11-25
measures were:

| Launch | `DOTNET_ROOT` | Shim exit |
|---|---|---|
| `env -u DOTNET_ROOT zsh -c 'bash -c ...'` | `$HOME/.dotnet` | 0 |
| `env -u DOTNET_ROOT bash -c ...` | empty | 150 |
| `env -u DOTNET_ROOT bash -i -c ...` | `$HOME/.dotnet` | not run |

So a process that starts `bash -c` directly can still fail the shim, with no
zsh in its parent chain. Cron, systemd units, and some IDE or agent hosts work
this way. For those, set `DOTNET_ROOT` in the launcher's own environment. Or
point `BASH_ENV` at a file that exports it.

Both bash fixes worked on 2026-12-29. The `pwsh` shim was no longer on that
machine, so the test used another .NET global tool shim,
`git-credential-manager`. It starts through the same .NET host:

| Launch | Shim exit | First line |
|---|---|---|
| `env -u DOTNET_ROOT bash -c '<shim> --version'` | 131 | `You must install .NET to run this application.` |
| The same, with `BASH_ENV` set to a file that exports `DOTNET_ROOT` | 0 | the version |
| `env DOTNET_ROOT="$HOME/.dotnet" bash -c '<shim> --version'` | 0 | the version |
| `DOTNET_ROOT` set to a directory that holds only .NET 8.0.28 | 150 | `You must install or update .NET to run this application.` |

Exit 131 means that the host found no .NET. Exit 150 means that it found .NET,
but no version that fits.

The test helper `tests/pwsh_launcher_probe.py` skips PowerShell tests when
`pwsh` cannot start (issue #7215). It also skips on both .NET host messages,
and the skip reason names `DOTNET_ROOT` (issue #7812). It never skips on CI. A
skip means that the PowerShell tests did not run, so repair the machine before
you change PowerShell code.

**`gh act` cannot reach the Docker API on a rootless Podman host.** On Ubuntu
with `podman-docker`, `/usr/bin/docker` is a shell shim that runs rootless
`podman`, so `docker info` passes. `gh act` does not use that shim. It opens the
Docker API socket at `/var/run/docker.sock`, which the package links to the
rootful socket `/run/podman/podman.sock`. That socket exists only when the
system `podman.socket` unit runs. On a rootless setup it does not, so the
`gh act -n` stage of `scripts/validation/run_workflow_local_test.py` fails.

Check the state. These commands only read state:

```bash
ls -l /var/run/docker.sock /run/podman/podman.sock "$XDG_RUNTIME_DIR/podman/podman.sock"
systemctl --user is-active podman.socket
echo "DOCKER_HOST=${DOCKER_HOST:-unset}"
```

The case applies when `/run/podman/podman.sock` is missing, the user socket
exists, and `DOCKER_HOST` is unset. Point Docker API clients at the user
socket, then push again:

```bash
systemctl --user enable --now podman.socket
export DOCKER_HOST="unix://$XDG_RUNTIME_DIR/podman/podman.sock"
curl --silent --unix-socket "${DOCKER_HOST#unix://}" http://d/_ping; echo
```

The `curl` line prints `OK`. To keep the fix, put the `export` line in your
shell profile. A process that the systemd user manager starts, such as a
desktop app or an agent host that runs `bash -c` without a login shell, reads
`~/.config/environment.d/*.conf` instead. That file takes `KEY=value` lines,
not `export`. Use the literal path, with your `id -u` value in place of 1000:

```text
DOCKER_HOST=unix:///run/user/1000/podman/podman.sock
```

An interactive SSH login reads your shell profile, so the `export` line
covers it. Cron and a non-interactive `ssh host cmd` can read neither file.
For cron, add the same `KEY=value` line at the top of your crontab
(`crontab -e`). For `ssh host cmd`, put the variable in the command:
`ssh host 'DOCKER_HOST=unix:///run/user/1000/podman/podman.sock cmd'`.

This is an environment fix, not a hook bypass: every hook still runs.
Measured on 2026-12-04: without `DOCKER_HOST`,
`gh act -n -W .github/workflows/cli-smoke.yml` failed with the `gh act` error
in Symptom. With it, the same command exited 0.

**The `mutation-safety` job reports incomplete mutation harness state.** A
killed mutation run left a marker. After the mutation process stops, run the
command that the job prints:

```bash
uv run --frozen python -m scripts.testing.mutation_workspace recover
```

`recover` clears a marker when the file at each target path holds the bytes
from the marker or from `HEAD`, so a commit or a rebase that changed a target
does not block it. It checks only the paths that the marker names. It
refuses a target with an uncommitted change, because that change may be a
leftover mutant. Inspect the change:

```bash
git status --short -- <path>
git diff HEAD -- <path>
git ls-files -v -- <path>
```

Commit the change if it is yours. If it is a mutant, restore the path with
`git restore --staged --worktree -- <path>`. Then run `recover` again.

If the diff is empty, use the case that matches:

- `git status --short` shows `MM`: a staged change differs from the file. The
  same restore command clears it.
- `git ls-files -v` shows a lowercase letter or `S`: an index flag hides the
  change. Clear it with
  `git update-index --no-assume-unchanged -- <path>` and
  `git update-index --no-skip-worktree -- <path>`, then inspect again.
- `git ls-files -v` prints nothing: Git does not track the path. Move the file
  aside, so that `git switch` can write the path, then follow the steps for a
  removed path below. `recover` still refuses a missing path.
- `git ls-files -v` shows `H` and `git status` is clean: only the line endings
  or a clean filter differ. Move the file aside, then restore the path.
- A commit removed the path, or made it or a parent directory a symlink:
  `recover` cannot compare it with `HEAD`. Run `git status` with no path, and
  commit or restore every tracked change, so that no mutant is left in a new
  location. Then run `recover` on the commit before the removal:

  ```bash
  removal=$(git log -1 --format=%H -- <path>)
  git switch --detach "$removal^"
  uv run --frozen python -m scripts.testing.mutation_workspace recover
  git switch -
  ```

  If you started on a detached `HEAD`, the last command is
  `git switch --detach -`.

**The pre-push gate asks for a review marker.** Follow
[the review marker guide](../../.claude/skills/review/resources/marker-and-no-task.md).

Never bypass a hook with `--no-verify` or by changing the hook settings. If a
hook blocks you for a reason unrelated to your diff, hand off the branch with the
measured reason.

## Escalate

`lefthook.yml` and `scripts/validation/` belong to `@rjmurillo`
(`.github/CODEOWNERS`). Open an issue with the full failure block when a gate
fails on a clean `main` checkout.

## Links

- [CONTRIBUTING.md: Setup Steps](../../CONTRIBUTING.md#setup-steps)
- [GOTCHAS.md](../../.agents/governance/GOTCHAS.md)
