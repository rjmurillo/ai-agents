"""Tests for ``scripts/bootstrap-vm.sh --repo-only``.

A session opened above this checkout never fires its SessionStart hook, so an
old image uv stops every ``uv`` command with "No interpreter found". This mode
is the repair. The tests run the whole shipped script against fake tools, in a
throwaway repository and HOME, so they need no network.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

from tests.require_support import require, require_equal
from tests.run_tool_support import Completed, run_tool

REPO_ROOT = Path(__file__).resolve().parents[1]
VM_BOOTSTRAP_PATH = REPO_ROOT / "scripts" / "bootstrap-vm.sh"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("git") is None,
    reason="the bootstrap provisions Linux containers and needs git",
)

# Knows the pin only once the installer has replaced it with the "new" build.
_FAKE_UV = """#!/usr/bin/env bash
echo "uv-{build} $*" >>"$CALL_LOG"
if [[ "$*" == *--project* ]]; then
    [[ -z "${PROJECT_SYNC_STALLS:-}" ]] || { trap '' TERM; exec sleep 90; }
    exit "${PROJECT_SYNC_EXIT:-0}"
fi
case "$1 $2" in
    "python list") [[ "{build}" == new ]] && echo "cpython-$3" ;;
    "--version ") echo "uv {build}" ;;
esac
exit 0
"""
# Stands in for the download: writes an installer that drops the new uv.
_FAKE_CURL = """#!/usr/bin/env bash
echo "curl $*" >>"$CALL_LOG"
while [[ $# -gt 0 ]]; do [[ "$1" == -o ]] && out="$2"; shift; done
cat >"$out" <<'EOF'
echo "installer no_modify_path=${UV_NO_MODIFY_PATH:-}" >>"$CALL_LOG"
echo "installer tokens=${GH_TOKEN:-}${GITHUB_TOKEN:-}" >>"$CALL_LOG"
dir="${UV_INSTALL_DIR:-${XDG_BIN_HOME:-$HOME/.local/bin}}"
mkdir -p "$dir" && cp "$NEW_UV" "$dir/uv"
EOF
"""
_SYSTEM_TOOLS = ["bash", "cat", "cp", "dirname", "env", "git", "grep", "mktemp"]
_SYSTEM_TOOLS += ["mkdir", "sh", "timeout", "tr"]
_ORIGIN_HEAD = "refs/remotes/origin/HEAD"
_CONFIG_ERROR = 2
_CREDENTIALS = {"GH_TOKEN": "x", "GITHUB_TOKEN": "x"}
_GATE_NPM_DIRS = [".", "scripts/ci/anti_slop_ts"]
_FORBIDDEN = ("sudo", "apt-get", "node", "pwsh", "gh", "wget", "python3")


def _tool(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


class _Sandbox:
    def __init__(self, root: Path) -> None:
        self._home = root / "home"
        self._repo = root / "repo"
        self._bin = root / "bin"
        self._log = root / "calls.log"
        self._new_uv = root / "new-uv"
        self._log.touch()
        _tool(self._home / ".local" / "bin" / "uv", _FAKE_UV.replace("{build}", "old"))
        _tool(self._new_uv, _FAKE_UV.replace("{build}", "new"))
        _tool(self._bin / "curl", _FAKE_CURL)
        for name in (*_FORBIDDEN, "npm", "actionlint", "yamllint"):
            _tool(self._bin / name, f'#!/usr/bin/env bash\necho "{name} $*" >>"$CALL_LOG"\n')
        (self._home / ".bashrc").write_text("# mine\n", encoding="utf-8")
        script = self._repo / "scripts" / "bootstrap-vm.sh"
        script.parent.mkdir(parents=True)
        shutil.copy(VM_BOOTSTRAP_PATH, script)
        for name, text in ((".python-version", "3.14.10\n"), ("uv.lock", ""), ("lefthook.yml", "")):
            (self._repo / name).write_text(text, encoding="utf-8")
        # A local origin with HEAD set keeps the clone repair off the network.
        self._git("init", "-q")
        self._git("remote", "add", "origin", (root / "gone").as_uri())
        self._git("symbolic-ref", _ORIGIN_HEAD, "refs/remotes/origin/main")

    def _git(self, *args: str) -> None:
        run_tool("git", *args, cwd=self._repo, check=True)

    def forget_origin_head(self) -> None:
        self._git("symbolic-ref", "--delete", _ORIGIN_HEAD)

    def set_hooks_path(self, scope: str, path: str) -> None:
        self._git("config", "extensions.worktreeConfig", "true")
        self._git("config", scope, "core.hooksPath", path)

    def run(self, *args: str, **extra_env: str) -> Completed:
        return run_tool(
            "bash",
            str(self._repo / "scripts" / "bootstrap-vm.sh"),
            *args,
            cwd=self._home,
            env={
                "HOME": str(self._home),
                "PATH": os.pathsep.join((str(self._bin), os.environ["PATH"])),
                "CALL_LOG": str(self._log),
                "TMPDIR": str(self._home),
                "NEW_UV": str(self._new_uv),
                # Never os.devnull: the default mode runs `git config --global`,
                # and git renames its lock file over the target. As root that
                # replaces the /dev/null device with a regular file.
                "GIT_CONFIG_GLOBAL": str(self._home / ".gitconfig"),
                **extra_env,
            },
        )

    def calls(self) -> list[str]:
        # A multi-line pwsh argument leaves blank lines in the log.
        lines = self._log.read_text(encoding="utf-8").splitlines()
        return [line for line in lines if line.strip()]

    def install_current_uv(self) -> None:
        shutil.copy(self._new_uv, self._home / ".local" / "bin" / "uv")

    def write(self, name: str, text: str) -> Path:
        path = self._repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def remove(self, name: str) -> None:
        (self._repo / name).unlink()

    def replace_npm(self, body: str) -> None:
        _tool(self._bin / "npm", f"#!/usr/bin/env bash\n{body}\n")

    def path_without_npm(self) -> str:
        # npm may share /usr/bin, so link the few tools the script needs instead.
        (self._bin / "npm").unlink()
        _tool(self._bin / "rm", "#!/usr/bin/env bash\n")
        for name in _SYSTEM_TOOLS:
            (self._bin / name).symlink_to(shutil.which(name) or name)
        return str(self._bin)

    def move_old_uv_ahead_on_path(self) -> None:
        (self._home / ".local" / "bin" / "uv").rename(self._bin / "uv")

    def write_home(self, name: str, text: str) -> None:
        (self._home / name).write_text(text, encoding="utf-8")

    def home_file(self, name: str) -> str | None:
        path = self._home / name
        return path.read_text(encoding="utf-8") if path.exists() else None

    def npm_ci_targets(self) -> list[str]:
        calls = [call.split() for call in self.calls() if call.startswith("npm ci")]
        return [call[call.index("--prefix") + 1] for call in calls]


def check_succeeded(result: Completed) -> None:
    require(result.returncode == 0, result.stderr)


def check_config_error(result: Completed, message: str) -> None:
    require_equal(result.returncode, _CONFIG_ERROR)
    require(message in result.stderr, result.stderr)


@pytest.fixture
def sandbox(tmp_path: Path) -> _Sandbox:
    return _Sandbox(tmp_path)


def test_replaces_a_uv_that_does_not_know_the_pin(sandbox: _Sandbox) -> None:
    result = sandbox.run("--repo-only")

    check_succeeded(result)
    calls = sandbox.calls()
    require("uv-old python list 3.14.10" in calls)
    require("installer no_modify_path=1" in calls)
    require("uv-new sync --frozen --extra dev" in calls)
    require("uv-new run --frozen lefthook install --reset-hooks-path" in calls)
    require("uv-new run --frozen lefthook check-install" in calls)
    require("uv-old sync --frozen --extra dev" not in calls)


def test_installs_uv_where_the_script_looks_for_it(sandbox: _Sandbox, tmp_path: Path) -> None:
    """The installer follows XDG_BIN_HOME, which need not be on PATH."""
    result = sandbox.run("--repo-only", XDG_BIN_HOME=str(tmp_path / "elsewhere"))

    check_succeeded(result)
    require("uv-new sync --frozen --extra dev" in sandbox.calls())


def test_keeps_a_uv_that_knows_the_pin(sandbox: _Sandbox) -> None:
    sandbox.install_current_uv()

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require(not any(call.startswith(("curl", "installer")) for call in sandbox.calls()))
    require("uv-new sync --frozen --extra dev" in sandbox.calls())


def test_leaves_the_rest_of_the_container_alone(sandbox: _Sandbox) -> None:
    """Sibling repositories share this HOME, so only uv and this checkout may change."""
    result = sandbox.run("--repo-only")

    check_succeeded(result)
    touched = {call.split()[0] for call in sandbox.calls()}
    require(touched.isdisjoint(_FORBIDDEN))
    require(not any("python install" in call for call in sandbox.calls()))
    require_equal(sandbox.home_file(".bashrc"), "# mine\n")
    require(sandbox.home_file(".gitconfig") is None)


def _add_gate_lockfiles(sandbox: _Sandbox) -> Path:
    sandbox.write("scripts/ci/anti_slop_ts/package-lock.json", "{}")
    sandbox.write("scripts/ci/anti_slop_rules/uv.lock", "")
    return sandbox.write("package-lock.json", "{}")


def test_installs_the_locked_gate_dependencies(sandbox: _Sandbox) -> None:
    _add_gate_lockfiles(sandbox)

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require("uv-new sync --frozen --project scripts/ci/anti_slop_rules" in sandbox.calls())
    require_equal(sandbox.npm_ci_targets(), _GATE_NPM_DIRS)
    npm_calls = [call for call in sandbox.calls() if call.startswith("npm ci")]
    require(all("--ignore-scripts" in call for call in npm_calls))
    # The gate tools are devDependencies, which NODE_ENV=production leaves out.
    require(all("--include=dev" in call for call in npm_calls))


def test_skips_npm_ci_while_the_install_is_newer_than_the_lockfile(sandbox: _Sandbox) -> None:
    lockfile = _add_gate_lockfiles(sandbox)
    sandbox.write("node_modules/.package-lock.json", "{}")
    os.utime(lockfile, (1, 1))

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require_equal(sandbox.npm_ci_targets(), ["scripts/ci/anti_slop_ts"])
    # Under NODE_ENV=production, npm ls passes without the tools unless told to look.
    require("npm ls --prefix . --include=dev" in sandbox.calls())


def test_reinstalls_when_an_earlier_install_left_out_the_tools(sandbox: _Sandbox) -> None:
    """npm ci --omit=dev also writes a newer hidden lockfile, without the tools."""
    lockfile = _add_gate_lockfiles(sandbox)
    sandbox.write("node_modules/.package-lock.json", "{}")
    os.utime(lockfile, (1, 1))
    sandbox.replace_npm('echo "npm $*" >>"$CALL_LOG"; [[ "$1" != ls ]]')

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require_equal(sandbox.npm_ci_targets(), _GATE_NPM_DIRS)


def test_a_failed_clone_repair_is_named_on_the_last_line(sandbox: _Sandbox) -> None:
    sandbox.forget_origin_head()

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require("INCOMPLETE: origin-head" in result.stdout.splitlines()[-1])


def test_a_failed_npm_ci_warns_and_does_not_abort(sandbox: _Sandbox) -> None:
    _add_gate_lockfiles(sandbox)
    sandbox.replace_npm("exit 1")

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require_equal(result.stderr.count("WARNING: npm ci in "), len(_GATE_NPM_DIRS))
    require("INCOMPLETE: npm:.,npm:scripts/ci/anti_slop_ts" in result.stdout)


def test_a_failed_analyzer_sync_warns_and_does_not_abort(sandbox: _Sandbox) -> None:
    _add_gate_lockfiles(sandbox)

    result = sandbox.run("--repo-only", PROJECT_SYNC_EXIT="1")

    check_succeeded(result)
    require("INCOMPLETE: anti-slop-rules" in result.stdout)
    require_equal(sandbox.npm_ci_targets(), _GATE_NPM_DIRS)


def test_a_stalled_analyzer_sync_is_cut_off(sandbox: _Sandbox) -> None:
    _add_gate_lockfiles(sandbox)

    result = sandbox.run("--repo-only", GATE_DEPS_TIMEOUT="1", PROJECT_SYNC_STALLS="1")

    check_succeeded(result)
    require("INCOMPLETE: anti-slop-rules" in result.stdout)


def test_a_missing_npm_warns_and_does_not_abort(sandbox: _Sandbox) -> None:
    _add_gate_lockfiles(sandbox)

    result = sandbox.run("--repo-only", PATH=sandbox.path_without_npm())

    check_succeeded(result)
    require_equal(result.stderr.count("WARNING: npm not found"), len(_GATE_NPM_DIRS))


def test_a_stalled_npm_ci_is_cut_off(sandbox: _Sandbox) -> None:
    """A hang must not eat the SessionStart hook budget."""
    _add_gate_lockfiles(sandbox)
    # Real npm outlives SIGTERM while a registry request hangs. It is one process,
    # so exec: the uutils timeout in Ubuntu 26.04 does not SIGKILL grandchildren.
    sandbox.replace_npm("trap '' TERM; exec sleep 90")

    result = sandbox.run("--repo-only", GATE_DEPS_TIMEOUT="1")

    check_succeeded(result)
    require_equal(result.stderr.count("WARNING: npm ci in "), len(_GATE_NPM_DIRS))


def test_warns_when_the_callers_path_still_finds_the_old_uv(sandbox: _Sandbox) -> None:
    sandbox.move_old_uv_ahead_on_path()

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require('Run: export PATH="$HOME/.local/bin:$PATH"' in result.stderr)
    require("INCOMPLETE: path" in result.stdout)


def test_hides_github_tokens_from_the_installer(sandbox: _Sandbox) -> None:
    result = sandbox.run("--repo-only", **_CREDENTIALS)

    check_succeeded(result)
    require("installer tokens=" in sandbox.calls())


_SHARED_HOOKS = "[core]\n\thooksPath = /shared/hooks\n"


@pytest.mark.parametrize(
    "files",
    [
        {".gitconfig": _SHARED_HOOKS},
        {".gitconfig": "[include]\n\tpath = extra\n", "extra": _SHARED_HOOKS},
    ],
    ids=["direct", "included"],
)
def test_keeps_a_shared_hooks_path(sandbox: _Sandbox, files: dict[str, str]) -> None:
    """Lefthook would overwrite hooks that every repository uses."""
    for name, text in files.items():
        sandbox.write_home(name, text)

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require("INCOMPLETE: git-hooks" in result.stdout)
    require(not any("lefthook install" in call for call in sandbox.calls()))
    require_equal(sandbox.home_file(".gitconfig"), files[".gitconfig"])


@pytest.mark.parametrize("scope", ["--local", "--worktree"])
def test_resets_a_hooks_path_set_in_this_checkout(sandbox: _Sandbox, scope: str) -> None:
    """An old clone's own setting is this checkout's to replace."""
    sandbox.set_hooks_path(scope, ".githooks")

    result = sandbox.run("--repo-only")

    check_succeeded(result)
    require("uv-new run --frozen lefthook install --reset-hooks-path" in sandbox.calls())


def test_missing_lockfile_is_a_config_error(sandbox: _Sandbox) -> None:
    sandbox.remove("uv.lock")

    result = sandbox.run("--repo-only")

    check_config_error(result, "needs uv.lock")


@pytest.mark.parametrize("args", [("--python",), ("--repo-only", "--python")])
def test_unknown_option_is_rejected_before_any_work(
    sandbox: _Sandbox, args: tuple[str, ...]
) -> None:
    result = sandbox.run(*args)

    check_config_error(result, "usage:")
    require_equal(sandbox.calls(), [])


def test_default_mode_still_provisions_the_system(sandbox: _Sandbox) -> None:
    """Negative control: every step --repo-only skips runs, through to the end."""
    _add_gate_lockfiles(sandbox)

    result = sandbox.run(**_CREDENTIALS)

    check_succeeded(result)
    calls = sandbox.calls()
    touched = {call.split()[0] for call in calls}
    require({"sudo", "node", "pwsh", "gh", "python3"} <= touched)
    require(any(call.startswith("gh auth") for call in calls))
    require("uv-new python install --default 3.14.10" in calls)
    bashrc = sandbox.home_file(".bashrc") or ""
    require(".venv/bin" in bashrc)
    require("SKIP_AUTOFIX" in bashrc)
    require("autocrlf" in (sandbox.home_file(".gitconfig") or ""))
    require_equal(sandbox.npm_ci_targets(), _GATE_NPM_DIRS)
    require("=== Done ===" in result.stdout)
