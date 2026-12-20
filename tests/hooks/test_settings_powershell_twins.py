"""PowerShell twins for the repo hook entries in .claude/settings.json.

Copilot CLI reads a repo .claude/settings.json for hooks and runs each
`command` in PowerShell on Windows. The POSIX anchor in those commands,
`cd "$CLAUDE_PROJECT_DIR"`, expands to an empty string there, because a
PowerShell variable needs the `env:` prefix to read the environment, and
`cd ""` lands in $HOME with success. The relative `.claude/hooks/...`
script then resolves under the user profile and Python reports `can't
open file`, once per entry. Every entry therefore carries a `powershell`
twin that Copilot prefers on Windows: it anchors with
`$env:COPILOT_PROJECT_DIR` behind an empty guard and runs `python`.
Claude Code keeps using `command` on every platform and ignores the twin.

Probe evidence lives in section 11 of
`src/claude/skills/agent-harness-reference/references/probe-evidence.md`.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value.forge.runner import run_command
from tests.pwsh_launcher_probe import require_working_pwsh

if TYPE_CHECKING:
    from evals.workflow_value.forge.runner import CommandResult

pytestmark = pytest.mark.windows_path

REPO_ROOT = Path(__file__).resolve().parents[2]
# Literal path on purpose: scripts/ci/windows_path_filter.py resolves test
# literals to tracked files, which is what routes this module to the
# test-windows-pwsh job when the settings change.
SETTINGS_REL = ".claude/settings.json"
SETTINGS = json.loads((REPO_ROOT / SETTINGS_REL).read_text(encoding="utf-8"))

# Read at import: tests/conftest.py clears CI before every test body, so a
# read inside a helper would never see it (tests/pwsh_launcher_probe.py).
_ON_CI = bool(os.environ.get("CI"))

_SH_ANCHOR = 'cd "$CLAUDE_PROJECT_DIR" && '
_PS_GUARD = "if ($env:COPILOT_PROJECT_DIR) { Set-Location $env:COPILOT_PROJECT_DIR }; "
# Operators Windows PowerShell 5.1 cannot parse. A twin using one would fail
# on exactly the oldest shell Copilot may drive on Windows.
_PS51_GAPS = ("&&", "||", "??")
# `$VAR` and `${VAR}` without the `env:` prefix are empty under PowerShell,
# which is the home jump this file guards against. `$(` opens a
# subexpression, so the pattern leaves it alone.
_BARE_PS_VARIABLE = re.compile(r"\$(?:\{(?!env:)[^}]*\}|(?!env:)[A-Za-z_])")


def _slash(text: str) -> str:
    """Collapse separator runs so Windows and POSIX stderr compare the same.

    CPython doubles each separator inside ``can't open file '...'`` (run
    30878223824, pinned by ``TestSeparatorNormalization`` in
    ``tests/build_scripts/test_generate_hooks_runtime_contract.py``; this
    module met the same shape on run 46952544904). A raw ``home in stderr``
    check fails on Windows for a reason outside the contract under test.

    Returns:
        The text with every backslash run replaced by one forward slash.
    """
    return re.sub(r"\\+", "/", text)


_RECALL_PROMPT = "how does claude hook group dispatch work"
_SHELL_ENV_VAR = "HOOK_POWERSHELL_UNDER_TEST"
_CLOUD_VARS = ("COPILOT_AGENT_PROMPT", "GITHUB_COPILOT_API_TOKEN")
# Ambient session state that would change hook behavior under test: the recall
# opt-out silences the recall twin, the remote pair arms the session-start
# installer, and an outer plugin root leaks into checkpoint and dispatcher.
_SCRUB_VARS = (
    "AI_AGENTS_MEMORY_RECALL",
    "CLAUDE_CODE_REMOTE",
    "CLAUDE_ENV_FILE",
    "CLAUDE_PLUGIN_ROOT",
)
_DROPPED_VARS = _CLOUD_VARS + _SCRUB_VARS


def _entries() -> list[tuple[str, str, dict]]:
    """Collect (event, label, hook) for every registered hook entry.

    Returns:
        One triple per hook entry in the settings file.
    """
    found = [
        (event, f"{event}[{group_index}]", hook)
        for event, groups in SETTINGS["hooks"].items()
        for group_index, group in enumerate(groups)
        for hook in group["hooks"]
    ]
    if not found:
        pytest.fail("settings carry no hook entries at all")
    return found


_CASES = _entries()
_IDS = [label for _, label, _ in _CASES]


def _invoked_script(core: str) -> tuple[str, str]:
    """Split a launcher core into its script path and trailing arguments.

    Returns:
        The repo relative script plus the argument string after it.
    """
    if "session-start.sh" in core:
        return (".claude/hooks/session-start.sh", "")
    parts = shlex.split(core)
    flag = parts.index("-u")
    return (parts[flag + 1], " ".join(parts[flag + 2 :]))


def _twin_cores(hook: dict) -> tuple[str, str]:
    """Strip anchors and fail-open tails from both twins of one entry.

    Returns:
        The (sh core, powershell core) invocation strings.
    """
    command = hook["command"]
    powershell = hook["powershell"]
    if not command.startswith(_SH_ANCHOR):
        pytest.fail(f"sh anchor moved: {command!r}")
    if not powershell.startswith(_PS_GUARD):
        pytest.fail(f"ps guard moved: {powershell!r}")
    sh_core = command.removeprefix(_SH_ANCHOR).removesuffix(" || true")
    ps_core = powershell.removeprefix(_PS_GUARD).removesuffix("; exit 0")
    return (sh_core, ps_core)


@pytest.mark.unit
def test_every_entry_carries_a_powershell_twin():
    missing = [
        label for _, label, hook in _CASES if "powershell" not in hook or not hook["powershell"]
    ]
    if missing:
        pytest.fail(f"entries without a powershell twin: {missing}")


@pytest.mark.unit
@pytest.mark.parametrize(("label", "hook"), [(label, hook) for _, label, hook in _CASES], ids=_IDS)
def test_twins_invoke_the_same_script_and_args(label, hook):
    sh_core, ps_core = _twin_cores(hook)
    if _invoked_script(ps_core) != _invoked_script(sh_core):
        pytest.fail(f"{label} twins run different scripts: {sh_core!r} vs {ps_core!r}")


@pytest.mark.unit
@pytest.mark.parametrize(("label", "hook"), [(label, hook) for _, label, hook in _CASES], ids=_IDS)
def test_powershell_stays_inside_windows_powershell_51(label, hook):
    present = [gap for gap in _PS51_GAPS if gap in hook["powershell"]]
    if present:
        pytest.fail(f"{label} uses a PS 5.1 gap: {present}")


@pytest.mark.unit
@pytest.mark.parametrize(("label", "hook"), [(label, hook) for _, label, hook in _CASES], ids=_IDS)
def test_powershell_uses_the_windows_interpreter(label, hook):
    powershell = hook["powershell"]
    is_bootstrap = "session-start.sh" in powershell
    bootstrap_ok = not is_bootstrap or (
        "Get-Command bash" in powershell and "} else {" in powershell
    )
    if not bootstrap_ok:
        pytest.fail(f"{label} bootstrap twin must probe bash and warn without it")
    if not is_bootstrap and ("python -u " not in powershell or "python3" in powershell):
        pytest.fail(f"{label} twin names the wrong interpreter")


@pytest.mark.unit
@pytest.mark.parametrize(("label", "hook"), [(label, hook) for _, label, hook in _CASES], ids=_IDS)
def test_powershell_never_expands_a_bare_variable(label, hook):
    match = _BARE_PS_VARIABLE.search(hook["powershell"])
    if match is not None:
        pytest.fail(f"{label} expands a bare variable at {match.group()!r}")


@pytest.mark.unit
def test_bare_variable_pattern_catches_plain_and_braced_forms():
    """The bare variable pattern flags plain and braced names only."""
    flagged = ["$FOO", "${HOME}", "cd $DIR && echo done"]
    for sample in flagged:
        if _BARE_PS_VARIABLE.search(sample) is None:
            pytest.fail(f"pattern missed a bare variable: {sample!r}")
    quiet = ["$env:COPILOT_PROJECT_DIR", "${env:HOME}", "$(Get-Date)"]
    for sample in quiet:
        if _BARE_PS_VARIABLE.search(sample) is not None:
            pytest.fail(f"pattern fired on safe syntax: {sample!r}")


def _shell_exe() -> str:
    """Name the PowerShell launcher under test.

    Returns:
        The override from the environment, else the pwsh default.
    """
    return os.environ.get(_SHELL_ENV_VAR) or "pwsh"


def _require_shell(exe: str) -> None:
    """Skip loud when the launcher under test cannot start here."""
    if exe == "pwsh":
        require_working_pwsh()
        return
    if _ON_CI and shutil.which(exe) is not None:
        return
    if shutil.which(exe) is None:
        pytest.skip(f"{exe} is not installed, so the twin run proves nothing")
    try:
        probe = run_command(
            [exe, "-NoProfile", "-NonInteractive", "-Command", '"shell-probe-ok"'],
            timeout=60,
        )
    except OSError as exc:
        pytest.skip(f"{exe} is installed but cannot be launched: {exc}")
    if probe.returncode == 0 and "shell-probe-ok" in probe.stdout:
        return
    output = probe.stderr
    if not output:
        output = probe.stdout
    lowered = output.strip().lower()
    if "snap-confine" in lowered or "permission denied" in lowered:
        pytest.skip(f"{exe} is installed but cannot start: {lowered.splitlines()[0]}")
    pytest.skip(f"{exe} ran but rejected the probe command: {lowered[:100]!r}")


def _require_python() -> None:
    """Skip loud when the twin interpreter is missing from PATH."""
    if shutil.which("python") is None:
        pytest.skip("the powershell twins invoke `python`, which is not on PATH")


def _copilot_env(scratch: Path) -> dict[str, str]:
    """Mirror the hook environment Copilot documents: repo root project dirs.

    Returns:
        The child environment with cloud flags and ambient session state
        dropped and both project directory variables pointed at this
        checkout.
    """
    env = {key: value for key, value in os.environ.items() if key not in _DROPPED_VARS}
    # Point git at a path that never exists, so hooks that fetch (checkout
    # freshness) fail closed locally instead of hitting the network or
    # moving the real tracking ref in the developer checkout.
    env["GIT_DIR"] = str(scratch / "no-git-here")
    virtual_env = env.pop("VIRTUAL_ENV", "")
    if virtual_env and "PATH" in env:
        venv_bin = {str(Path(virtual_env) / "bin"), str(Path(virtual_env) / "Scripts")}
        env["PATH"] = os.pathsep.join(
            entry for entry in env["PATH"].split(os.pathsep) if entry not in venv_bin
        )
    project_dir = str(REPO_ROOT)
    env["COPILOT_PROJECT_DIR"] = project_dir
    env["CLAUDE_PROJECT_DIR"] = project_dir
    return env


def _payload(event: str) -> dict:
    """Build one hook payload carrying the fields every shim reads.

    Returns:
        A superset payload: the event name plus the recall prompt.
    """
    return {
        "hook_event_name": event,
        "session_id": "powershell-twin",
        "cwd": str(REPO_ROOT),
        "prompt": _RECALL_PROMPT,
    }


def _run_shell(exe: str, script: str, payload: dict, cwd: Path) -> CommandResult:
    """Run one hook string the way the launcher would run it.

    Returns:
        The completed launcher process with text streams captured.
    """
    return run_command(
        [exe, "-NoProfile", "-NonInteractive", "-Command", script],
        stdin_text=json.dumps(payload),
        cwd=cwd,
        env=_copilot_env(cwd),
        timeout=180,
    )


@pytest.mark.unit
@pytest.mark.parametrize(("event", "label", "hook"), _CASES, ids=_IDS)
def test_powershell_twins_run_from_a_foreign_cwd(event, label, hook, tmp_path):
    """Each twin resolves its script when the launcher starts outside the repo."""
    exe = _shell_exe()
    _require_shell(exe)
    _require_python()
    userland = tmp_path / "userland"
    userland.mkdir()
    result = _run_shell(exe, hook["powershell"], _payload(event), userland)
    if result.returncode != 0:
        pytest.fail(f"{label} twin exited {result.returncode}: {result.stderr}")
    if "can't open file" in result.stderr:
        pytest.fail(f"{label} twin missed its script: {result.stderr}")


def _imports_frontmatter(interpreter: str) -> bool:
    """True when one interpreter imports the recall parser dependency.

    Returns:
        True when `import frontmatter` exits cleanly there.
    """
    probe = run_command([interpreter, "-c", "import frontmatter"], timeout=60)
    return probe.returncode == 0


def _recall_mechanism_ready() -> bool:
    """True when recall can reach its parser on this box.

    Returns:
        True when a project venv interpreter exists for the hook reexec,
        or the twin interpreter already imports frontmatter.
    """
    venv = REPO_ROOT / ".venv"
    candidates = (venv / "bin" / "python", venv / "Scripts" / "python.exe")
    venv_ready = any(candidate.is_file() for candidate in candidates)
    interpreter = shutil.which("python")
    return venv_ready or (interpreter is not None and _imports_frontmatter(interpreter))


@pytest.mark.unit
def test_recall_twin_emits_memory_context(tmp_path):
    """The recall twin returns context through PowerShell like the sh twin."""
    if not _recall_mechanism_ready():
        pytest.skip("recall needs frontmatter or a project .venv; neither is here")
    case = next(case for case in _CASES if case[0] == "UserPromptSubmit")
    event, label, hook = case
    exe = _shell_exe()
    _require_shell(exe)
    _require_python()
    userland = tmp_path / "userland"
    userland.mkdir()
    result = _run_shell(exe, hook["powershell"], _payload(event), userland)
    if result.returncode != 0:
        pytest.fail(f"{label} twin exited {result.returncode}: {result.stderr}")
    if not result.stdout.startswith("<memory-context>"):
        pytest.fail(f"{label} twin returned no context: {result.stdout[:200]!r}")


@pytest.mark.unit
def test_posix_command_fails_open_under_powershell(tmp_path):
    """Negative control: the sh anchor replays the reported failure in pwsh.

    `cd "$CLAUDE_PROJECT_DIR"` reads an empty PowerShell variable even when
    Copilot exports the environment value, lands in $HOME, and Python cannot
    open the repo relative script. If this stops failing, the twin exists to
    no purpose and the harness lost its teeth.
    """
    exe = _shell_exe()
    if exe != "pwsh":
        pytest.skip("the reported failure shape needs &&, which is pwsh-only")
    _require_shell(exe)
    probe = run_command(
        [exe, "-NoProfile", "-NonInteractive", "-Command", "python3 -c \"print('probe-ok')\""],
        timeout=60,
    )
    usable = probe.returncode == 0 and "probe-ok" in probe.stdout
    if not usable:
        pytest.skip("python3 cannot run here, so the sh shape cannot reach the script")
    case = next(case for case in _CASES if case[0] == "UserPromptSubmit")
    event, label, hook = case
    userland = tmp_path / "userland"
    userland.mkdir()
    result = _run_shell(exe, hook["command"], _payload(event), userland)
    if result.returncode == 0:
        pytest.fail(f"{label} sh anchor unexpectedly resolved under PowerShell")
    if "can't open file" not in result.stderr:
        pytest.fail(f"{label} failure misses the signature: {result.stderr}")
    home = _slash(str(Path.home())).lower()
    if home not in _slash(result.stderr).lower():
        pytest.fail(f"{label} failure is not home anchored: {result.stderr}")
    if ".claude" not in result.stderr:
        pytest.fail(f"{label} failure names no hooks path: {result.stderr}")


@pytest.mark.unit
def test_home_check_matches_the_observed_windows_stderr():
    """The verbatim Windows failure from run 46952544904, as a regression test.

    The interpreter prefix carries single separators and the quoted path
    carries doubled ones. The home comparison must normalize both sides or
    the negative control fails on Windows while every POSIX run stays green.
    """
    stderr = (
        r"C:\hostedtoolcache\windows\Python\3.15.2\x64\python3.exe: "
        r"can't open file 'C:\\Users\\runneradmin\\.claude\\hooks"
        r"\\UserPromptSubmit\\invoke_memory_recall.py': "
        "[Errno 2] No such file or directory\n"
    )
    home = _slash(r"C:\Users\runneradmin").lower()
    if home not in _slash(stderr).lower():
        pytest.fail(f"normalized home misses the observed stderr: {stderr!r}")


@pytest.mark.unit
def test_home_check_rejects_a_path_it_does_not_name():
    """Guard the guard: normalization must not make everything match."""
    stderr = r"can't open file 'C:\\Users\\runneradmin\\.claude\\hooks\\x.py'"
    elsewhere = _slash(r"C:\Users\someone-else").lower()
    if elsewhere in _slash(stderr).lower():
        pytest.fail(f"normalized home matched a foreign path: {stderr!r}")


@pytest.mark.unit
def test_empty_cd_lands_in_home(tmp_path):
    """Mechanism control: an empty cd target moves a PowerShell launcher home."""
    exe = _shell_exe()
    _require_shell(exe)
    script = 'cd "$env:HOOK_TWIN_UNSET_SENTINEL"; (Get-Location).Path'
    result = _run_shell(exe, script, {}, tmp_path)
    if result.returncode != 0:
        pytest.fail(result.stderr)
    if result.stdout.strip().lower() != str(Path.home()).lower():
        pytest.fail(f"empty cd did not land home: {result.stdout!r}")


@pytest.mark.unit
def test_hook_env_points_git_at_a_missing_dir(tmp_path):
    """Hooks under test must not fetch from or move the real tracking ref."""
    env = _copilot_env(tmp_path)
    if "GIT_DIR" not in env:
        pytest.fail("hook env leaves git pointed at the real checkout")
    if Path(env["GIT_DIR"]).exists():
        pytest.fail(f"hook env git dir exists: {env['GIT_DIR']}")


@pytest.mark.unit
def test_hook_env_scrubs_ambient_session_state(tmp_path, monkeypatch):
    """Outer session exports must not change hook behavior under test."""
    for name in _DROPPED_VARS:
        monkeypatch.setenv(name, "1")
    env = _copilot_env(tmp_path)
    leaked = [name for name in _DROPPED_VARS if name in env]
    if leaked:
        pytest.fail(f"hook env leaked ambient state: {leaked}")
