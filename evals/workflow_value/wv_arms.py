"""Arm definitions: how each harness starts with and without the toolkit.

Arms:

  base     the harness with no plugin.
  aa       the same configuration as base. It is the A/A control.
  toolkit  the installed default plugin tree at the arm commit: `src/claude`
           through `--plugin-dir` for Claude Code, and `src/codex` through
           `codex plugin marketplace add` plus `codex plugin add` and the
           bundled `install_agents.py --user` for Codex.
  lean     Claude Code only: the output of `scripts/build_lean_plugin.py`
           for the same `src/claude` tree.

Every run gets a fresh `HOME`, a fresh harness config folder, and an
environment built from an allowlist. The provider endpoint and its key come
from the caller's environment (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`)
and are never written to a committed file.

Both harnesses run with their permission prompts off, because no person is
there to answer them. `jail` is the boundary that makes this safe: it wraps
the launch in bubblewrap (`bwrap`). Inside the jail the whole filesystem is
read-only, the caller's home folder and `/tmp` are empty, and only the run's
sandbox folder is writable. The jail keeps the network, because the provider
endpoint can be on the loopback interface.
"""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path
from typing import NamedTuple

from .wv_assets import PLUGIN, Assets, build_assets
from .wv_assets import run_setup as _run
from .wv_types import HarnessError

# `Assets` and `build_assets` live in `wv_assets.py`. Callers keep reaching them here.
__all__ = ["Assets", "build_assets"]

HARNESS_ARMS: dict[str, tuple[str, ...]] = {
    "claude": ("base", "toolkit", "lean", "aa"),
    "codex": ("base", "toolkit", "aa"),
}
CODEX_MARKETPLACE = "ai-agents"
PROVIDER_KEY_ENV = "WV_PROVIDER_KEY"
# Three toolkit skills pin `model: haiku`. Without these pins a run that starts one
# serves a second model, and the run is void.
MODEL_PIN_ENV = (
    "CLAUDE_CODE_SUBAGENT_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
)
PASS_THROUGH = ("LANG", "LC_ALL", "TZ", "SSL_CERT_FILE", "SSL_CERT_DIR", "UV_CACHE_DIR")


class Launch(NamedTuple):
    """What to execute for one run."""

    argv: list[str]
    env: dict[str, str]
    stdin: str | None
    plugin_root: str | None


class RunSpec(NamedTuple):
    """The values that pick one run of one arm: arm, model, effort, prompt, ssh command."""

    arm: str
    model: str
    effort: str
    prompt: str
    ssh: str


class JailSpace(NamedTuple):
    """The folders a jailed run sees.

    `locked` names folders inside `writable` that the run can read and not change.
    """

    writable: Path | None = None
    chdir: Path | None = None
    home: Path | None = None
    locked: tuple[Path, ...] = ()


def write_gh_launcher(root: Path, python: str) -> None:
    """Write `<root>/bin/gh`, which runs the stub copy beside it."""
    launcher = root / "bin" / "gh"
    launcher.write_text(
        f"#!{python}\n"
        "import os\nimport sys\n"
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
        "from forge import gh_stub\n"
        "sys.exit(gh_stub.main())\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)


def base_env(root: Path, assets: Assets, ssh: str) -> dict[str, str]:
    """Return the environment every arm shares.

    Returns:
        The environment mapping for one arm process.
    """
    home = root / "home"
    home.mkdir(exist_ok=True)
    env = {
        "HOME": str(home),
        "PATH": os.pathsep.join(
            [str(root / "bin"), str(assets.venv_bin), os.environ.get("PATH", "")]
        ),
        "TERM": "dumb",
        "NO_COLOR": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_SSH_COMMAND": ssh,
        "GH_CONFIG_DIR": str(home / ".config" / "gh"),
        "GH_PROMPT_DISABLED": "1",
    }
    env.update({name: os.environ[name] for name in PASS_THROUGH if name in os.environ})
    env.setdefault("LANG", "C.UTF-8")
    return env


def provider() -> tuple[str, str]:
    """Return (endpoint, key) from the caller's environment.

    Returns:
        The provider endpoint and its key.

    Raises:
        HarnessError: When the endpoint or the key is not set.
    """
    endpoint = os.environ.get("ANTHROPIC_BASE_URL", "").rstrip("/")
    key = os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
    if not endpoint or not key:
        msg = "set ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN for the provider endpoint"
        raise HarnessError(msg)
    return endpoint, key


def claude_launch(spec: RunSpec, root: Path, assets: Assets) -> Launch:
    """Build the Claude Code launch for one arm.

    Returns:
        The launch.

    Raises:
        HarnessError: When the arm is unknown or the lean build is missing.
    """
    arm = spec.arm
    endpoint, key = provider()
    config = root / "claude-config"
    config.mkdir(exist_ok=True)
    env = base_env(root, assets, spec.ssh)
    env.update(
        {
            "CLAUDE_CONFIG_DIR": str(config),
            "ANTHROPIC_BASE_URL": endpoint,
            "ANTHROPIC_AUTH_TOKEN": key,
            **dict(zip(MODEL_PIN_ENV, [spec.model] * len(MODEL_PIN_ENV), strict=True)),
        }
    )
    argv = [
        "claude", "-p", "--output-format", "stream-json", "--verbose",
        "--model", spec.model, "--effort", spec.effort,
        "--dangerously-skip-permissions",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--disallowedTools", "WebFetch", "WebSearch",
    ]  # fmt: skip
    plugin: Path | None = None
    if arm == "toolkit":
        plugin = assets.claude_plugin
    elif arm == "lean":
        if assets.lean_plugin is None:
            msg = "lean arm needs the lean build"
            raise HarnessError(msg)
        plugin = assets.lean_plugin
    elif arm not in {"base", "aa"}:
        msg = f"unknown claude arm {arm}"
        raise HarnessError(msg)
    if plugin is not None:
        argv[2:2] = ["--plugin-dir", str(plugin)]
    return Launch(argv, env, spec.prompt, str(plugin) if plugin else None)


def codex_config(model: str, effort: str, endpoint: str) -> str:
    """Return the `config.toml` text for one Codex run.

    Returns:
        The file text.
    """
    return (
        f'model = "{model}"\n'
        f'model_reasoning_effort = "{effort}"\n'
        'model_provider = "evalprovider"\n'
        'approval_policy = "never"\n\n'
        "[model_providers.evalprovider]\n"
        'name = "evalprovider"\n'
        f'base_url = "{endpoint}/v1"\n'
        'wire_api = "responses"\n'
        f'env_key = "{PROVIDER_KEY_ENV}"\n'
    )


def codex_launch(spec: RunSpec, root: Path, assets: Assets) -> Launch:
    """Build the Codex launch for one arm. The toolkit arm installs the plugin first.

    Returns:
        The launch.

    Raises:
        HarnessError: When the arm is unknown or the plugin cache is empty.
    """
    arm = spec.arm
    endpoint, key = provider()
    codex_home = root / "codex-home"
    codex_home.mkdir(exist_ok=True)
    (codex_home / "config.toml").write_text(
        codex_config(spec.model, spec.effort, endpoint), encoding="utf-8"
    )
    env = base_env(root, assets, spec.ssh)
    env.update({"CODEX_HOME": str(codex_home), PROVIDER_KEY_ENV: key})
    plugin_root: str | None = None
    if arm == "toolkit":
        _run(["codex", "plugin", "marketplace", "add", str(assets.export)], env=env, cwd=root)
        _run(["codex", "plugin", "add", f"{PLUGIN}@{CODEX_MARKETPLACE}"], env=env, cwd=root)
        cache = codex_home / "plugins" / "cache" / CODEX_MARKETPLACE / PLUGIN
        versions = sorted(p for p in cache.iterdir() if p.is_dir()) if cache.is_dir() else []
        if not versions:
            msg = f"codex plugin cache is empty: {cache}"
            raise HarnessError(msg)
        plugin_root = str(versions[-1])
        _run(
            [assets.python, "-I", str(versions[-1] / "install_agents.py"), "--user"],
            env=env,
            cwd=root,
        )
    elif arm not in {"base", "aa"}:
        msg = f"unknown codex arm {arm}"
        raise HarnessError(msg)
    argv = [
        "codex", "exec", "--json", "--skip-git-repo-check",
        "--dangerously-bypass-approvals-and-sandbox", "-m", spec.model, "--", spec.prompt,
    ]  # fmt: skip
    return Launch(argv, env, None, plugin_root)


def launch(harness: str, spec: RunSpec, root: Path, assets: Assets) -> Launch:
    """Build the launch for `spec.arm` on `harness`.

    Returns:
        The launch.

    Raises:
        HarnessError: When the arm is not defined on the harness.
    """
    if spec.arm not in HARNESS_ARMS.get(harness, ()):
        msg = f"arm {spec.arm} is not defined on {harness}"
        raise HarnessError(msg)
    builder = claude_launch if harness == "claude" else codex_launch
    return builder(spec, root, assets)


def _arm_binds(assets: Assets, arm: str) -> list[Path]:
    extra: dict[str, list[Path]] = {
        "base": [],
        "aa": [],
        "toolkit": [assets.export],
        "lean": [assets.lean_plugin.parent] if assets.lean_plugin else [],
    }
    if arm not in extra:
        msg = f"unknown arm {arm}"
        raise HarnessError(msg)
    return extra[arm]


def jail_binds(assets: Assets, arm: str) -> list[Path]:
    """Return the read-only paths a jailed run needs when they sit under the hidden home.

    Every arm gets the check interpreter, its venv, and the install folders of
    the two CLIs and of node. The toolkit arm also gets the export. The lean
    arm also gets the lean folder. No arm sees the plugin tree of another arm.
    The observer and a base run pass `base`.

    Returns:
        The sorted paths that exist.

    """
    wanted = [assets.venv_bin.parent, Path(assets.python).resolve().parent.parent]
    wanted += _arm_binds(assets, arm)
    for tool in ("claude", "codex", "node"):
        found = shutil.which(tool)
        if found:
            wanted += [Path(found).parent, Path(found).resolve().parent]
            if tool == "node":
                wanted.append(Path(found).resolve().parent.parent)
    return sorted({path for path in wanted if path.exists()})


def check_hidden(paths: list[Path]) -> None:
    """Refuse a path that the jail does not hide.

    The jail hides only the home folder. A repo, run folder, or cache outside
    it stays readable by the run.

    Raises:
        HarnessError: When a path is not under `Path.home()`.
    """
    home = Path.home().resolve()
    outside = [str(path) for path in paths if not path.resolve().is_relative_to(home)]
    if outside:
        msg = f"not under the hidden home {home}: {', '.join(outside)}"
        raise HarnessError(msg)


# Folders that hold the sockets of host services. A jailed run sees them empty.
# The paths are data, not temp files, so they are built from parts.
JAIL_HIDDEN = tuple(str(Path(os.sep, *parts)) for parts in (("tmp",), ("var", "tmp"), ("run",)))
# The one part of `/run` a run needs: the resolver file that `/etc/resolv.conf` points to.
JAIL_KEPT = ("/run/systemd/resolve",)


def jail_command(
    argv: list[str], binds: list[Path], space: JailSpace | None = None, *, network: bool = True
) -> list[str]:
    """Return `argv` wrapped in bubblewrap.

    The whole filesystem is read-only. The caller's home and every folder in
    `JAIL_HIDDEN` are replaced by empty ones, so the sockets of host services
    (a container engine, a virtual machine manager, a debugger pipe) are out of
    reach. This holds for sockets that have a path. An abstract unix socket (a name that
    starts with `@` and has no file) is not hidden when `network` is True, because the jail
    keeps the network namespace of the host then. `binds` show again, read-only, inside the hidden home. Only
    `space.writable` (and the new `/tmp`) accepts writes. Each folder in
    `space.locked` is mounted read-only after the writable folder, because a
    later mount wins. The jailed process gets its own session, so it has no
    controlling terminal.

    Returns:
        The wrapped command line.

    Raises:
        HarnessError: When `bwrap` is not on PATH.
    """
    space = space or JailSpace()
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        msg = "bubblewrap (`bwrap`) is not on PATH; a run needs it for isolation"
        raise HarnessError(msg)
    out = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    for path in (str(space.home or Path.home()), *JAIL_HIDDEN):
        out += ["--tmpfs", path]
    for path in JAIL_KEPT:
        if Path(path).is_dir():
            out += ["--ro-bind", path, path]
    for bind in binds:
        out += ["--ro-bind", str(bind), str(bind)]
    if space.writable is not None:
        out += ["--bind", str(space.writable), str(space.writable)]
    for folder in space.locked:
        out += ["--ro-bind", str(folder), str(folder)]
    out += ["--new-session", "--die-with-parent"]
    out += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup-try"]
    if not network:
        out.append("--unshare-net")
    out += ["--chdir", str(space.chdir or "/")]
    return [*out, "--", *argv]


class Rollouts(NamedTuple):
    """The Codex rollout files of one sandbox: the ones safe to read, and the count of the rest."""

    files: list[Path]
    unsafe: int


def rollout_files(root: Path) -> Rollouts:
    """List the Codex rollout files of the sandbox `root` that are safe to read on the host.

    The run can write `root/codex-home`, so a name that matches `rollout-*.jsonl` may be a
    symlink to a host file or a FIFO that blocks a reader with no limit, and any folder on
    the way may be a link too. Only a regular file whose real path is under `root` is safe.
    The other names are counted, so the record shows that the run planted them. A linked
    folder below `sessions` is counted too: the walk does not go into it, so a rollout
    in it is never read.

    Returns:
        The safe paths in path order, and the count of names that are not safe.
    """
    real = root.resolve()
    found: list[Path] = []
    unsafe = 0
    sessions = root / "codex-home" / "sessions"
    unsafe += sum(1 for path in sessions.rglob("*") if path.is_symlink() and path.is_dir())
    for path in sorted(sessions.rglob("rollout-*.jsonl")):
        try:
            safe = stat.S_ISREG(path.lstat().st_mode) and path.resolve().is_relative_to(real)
        except OSError:
            safe = False
        if safe:
            found.append(path)
        else:
            unsafe += 1
    return Rollouts(found, unsafe)


def jail(launch: Launch, root: Path, binds: list[Path], home: Path | None = None) -> Launch:
    """Wrap a launch so that it can write only inside `root`. It keeps the network.

    The stand-in forge in `root/bin` stays read-only, so a run cannot change the
    program that answers `gh`.

    Returns:
        The launch with the jailed argv.
    """
    locked = tuple(path for path in (root / "bin",) if path.is_dir())
    space = JailSpace(writable=root, chdir=root / "work", home=home, locked=locked)
    return launch._replace(argv=jail_command(launch.argv, binds, space))
