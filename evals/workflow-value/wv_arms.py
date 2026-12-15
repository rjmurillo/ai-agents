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

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HARNESS_ARMS: dict[str, tuple[str, ...]] = {
    "claude": ("base", "toolkit", "lean", "aa"),
    "codex": ("base", "toolkit", "aa"),
}
PLUGIN = "project-toolkit"
CODEX_MARKETPLACE = "ai-agents"
PROVIDER_KEY_ENV = "WV_PROVIDER_KEY"
SETUP_TIMEOUT = 180
PASS_THROUGH = ("LANG", "LC_ALL", "TZ", "SSL_CERT_FILE", "SSL_CERT_DIR", "UV_CACHE_DIR")


class ArmError(RuntimeError):
    """An arm could not be prepared."""


@dataclass(frozen=True)
class Assets:
    """Shared, read-only inputs built once per arm commit."""

    commit: str
    export: Path
    lean_plugin: Path | None
    lean_digest: str | None
    python: str
    venv_bin: Path

    @property
    def claude_plugin(self) -> Path:
        return self.export / "src" / "claude"


@dataclass(frozen=True)
class Launch:
    """What to execute for one run."""

    argv: list[str]
    env: dict[str, str]
    stdin: str | None
    plugin_root: str | None


def _run(argv: list[str], env: dict[str, str] | None = None, cwd: Path | None = None) -> str:
    done = subprocess.run(
        argv,
        env=env,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=SETUP_TIMEOUT,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode != 0:
        raise ArmError(
            f"{' '.join(argv[:4])}: exit {done.returncode}: {done.stderr.strip()[-300:]}"
        )
    return done.stdout


def build_assets(repo: Path, commit: str, cache: Path, with_lean: bool = True) -> Assets:
    """Export the plugin trees at `commit` and build the lean copy. Idempotent."""
    sha = _run(["git", "rev-parse", f"{commit}^{{commit}}"], cwd=repo).strip()
    home = cache / "arms" / sha
    export = home / "export"
    if not (export / "src" / "claude").is_dir():
        export.mkdir(parents=True, exist_ok=True)
        archive = home / "export.tar"
        _run(
            [
                "git",
                "archive",
                "-o",
                str(archive),
                sha,
                "src/claude",
                "src/codex",
                ".agents/plugins",
            ],
            cwd=repo,
        )
        _run(["tar", "-xf", str(archive), "-C", str(export)])
        archive.unlink()
    lean_dir, digest = home / "lean", None
    summary = home / "lean.json"
    if with_lean and not summary.is_file():
        out = _run(
            [
                sys.executable,
                str(repo / "scripts" / "build_lean_plugin.py"),
                "--out",
                str(lean_dir),
                "--source",
                str(export / "src" / "claude"),
                "--json",
            ],
            cwd=repo,
        )
        summary.write_text(out, encoding="utf-8")
    if with_lean:
        digest = str(json.loads(summary.read_text(encoding="utf-8"))["plugin_tree_sha256"])
    venv = cache / "venv"
    if not (venv / "bin" / "python").is_file():
        _run(["uv", "venv", "-q", str(venv)])
        _run(["uv", "pip", "install", "-q", "--python", str(venv / "bin" / "python"), "pytest"])
    return Assets(
        commit=sha,
        export=export,
        lean_plugin=lean_dir / PLUGIN if with_lean else None,
        lean_digest=digest,
        python=str(venv / "bin" / "python"),
        venv_bin=venv / "bin",
    )


def write_gh_launcher(root: Path, python: str) -> None:
    """Write `<root>/bin/gh`, which runs the stub copy beside it."""
    launcher = root / "bin" / "gh"
    launcher.write_text(
        f"#!{python}\n"
        "import os\nimport sys\n"
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
        "import gh_stub\n"
        "sys.exit(gh_stub.main())\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)


def base_env(root: Path, assets: Assets, ssh: str) -> dict[str, str]:
    """Return the environment every arm shares."""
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
    """Return (endpoint, key) from the caller's environment."""
    endpoint = os.environ.get("ANTHROPIC_BASE_URL", "").rstrip("/")
    key = os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
    if not endpoint or not key:
        raise ArmError("set ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN for the provider endpoint")
    return endpoint, key


def claude_launch(
    arm: str, root: Path, assets: Assets, model: str, effort: str, prompt: str, ssh: str
) -> Launch:
    """Build the Claude Code launch for one arm."""
    endpoint, key = provider()
    config = root / "claude-config"
    config.mkdir(exist_ok=True)
    env = base_env(root, assets, ssh)
    env.update(
        {
            "CLAUDE_CONFIG_DIR": str(config),
            "ANTHROPIC_BASE_URL": endpoint,
            "ANTHROPIC_AUTH_TOKEN": key,
        }
    )
    argv = [
        "claude", "-p", "--output-format", "stream-json", "--verbose",
        "--model", model, "--effort", effort,
        "--dangerously-skip-permissions",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--disallowedTools", "WebFetch", "WebSearch",
    ]  # fmt: skip
    plugin: Path | None = None
    if arm == "toolkit":
        plugin = assets.claude_plugin
    elif arm == "lean":
        if assets.lean_plugin is None:
            raise ArmError("lean arm needs the lean build")
        plugin = assets.lean_plugin
    elif arm not in ("base", "aa"):
        raise ArmError(f"unknown claude arm {arm}")
    if plugin is not None:
        argv[2:2] = ["--plugin-dir", str(plugin)]
    return Launch(argv, env, prompt, str(plugin) if plugin else None)


def codex_config(model: str, effort: str, endpoint: str) -> str:
    """Return the `config.toml` text for one Codex run."""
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


def codex_launch(
    arm: str, root: Path, assets: Assets, model: str, effort: str, prompt: str, ssh: str
) -> Launch:
    """Build the Codex launch for one arm. The toolkit arm installs the plugin first."""
    endpoint, key = provider()
    codex_home = root / "codex-home"
    codex_home.mkdir(exist_ok=True)
    (codex_home / "config.toml").write_text(codex_config(model, effort, endpoint), encoding="utf-8")
    env = base_env(root, assets, ssh)
    env.update({"CODEX_HOME": str(codex_home), PROVIDER_KEY_ENV: key})
    plugin_root: str | None = None
    if arm == "toolkit":
        _run(["codex", "plugin", "marketplace", "add", str(assets.export)], env=env, cwd=root)
        _run(["codex", "plugin", "add", f"{PLUGIN}@{CODEX_MARKETPLACE}"], env=env, cwd=root)
        cache = codex_home / "plugins" / "cache" / CODEX_MARKETPLACE / PLUGIN
        versions = sorted(p for p in cache.iterdir() if p.is_dir()) if cache.is_dir() else []
        if not versions:
            raise ArmError(f"codex plugin cache is empty: {cache}")
        plugin_root = str(versions[-1])
        _run(
            [assets.python, "-I", str(versions[-1] / "install_agents.py"), "--user"],
            env=env,
            cwd=root,
        )
    elif arm not in ("base", "aa"):
        raise ArmError(f"unknown codex arm {arm}")
    argv = [
        "codex", "exec", "--json", "--skip-git-repo-check",
        "--dangerously-bypass-approvals-and-sandbox", "-m", model, "--", prompt,
    ]  # fmt: skip
    return Launch(argv, env, None, plugin_root)


def launch(
    harness: str,
    arm: str,
    root: Path,
    assets: Assets,
    model: str,
    effort: str,
    prompt: str,
    ssh: str,
) -> Launch:
    """Build the launch for `arm` on `harness`."""
    if arm not in HARNESS_ARMS.get(harness, ()):
        raise ArmError(f"arm {arm} is not defined on {harness}")
    builder = claude_launch if harness == "claude" else codex_launch
    return builder(arm, root, assets, model, effort, prompt, ssh)


def jail_binds(assets: Assets) -> list[Path]:
    """Return the read-only paths a jailed run needs when they sit under the hidden home.

    They are the arm assets, the check interpreter, and the install folders of
    the two CLIs and of node.
    """
    wanted = [assets.export.parent, assets.venv_bin.parent]
    wanted.append(Path(assets.python).resolve().parent.parent)
    for tool in ("claude", "codex", "node"):
        found = shutil.which(tool)
        if found is None:
            continue
        wanted += [Path(found).parent, Path(found).resolve().parent]
        if tool == "node":
            wanted.append(Path(found).resolve().parent.parent)
    return sorted({path for path in wanted if path.exists()})


# Folders that hold the sockets of host services. A jailed run sees them empty.
JAIL_HIDDEN = ("/tmp", "/var/tmp", "/run")
# The one part of `/run` a run needs: the resolver file that `/etc/resolv.conf` points to.
JAIL_KEPT = ("/run/systemd/resolve",)


def jail_command(
    argv: list[str],
    binds: list[Path],
    writable: Path | None = None,
    chdir: Path | None = None,
    home: Path | None = None,
    network: bool = True,
) -> list[str]:
    """Return `argv` wrapped in bubblewrap.

    The whole filesystem is read-only. The caller's home and every folder in
    `JAIL_HIDDEN` are replaced by empty ones, so the sockets of host services
    (a container engine, a virtual machine manager, a debugger pipe) are out of
    reach. `binds` show again, read-only, inside the hidden home. Only
    `writable` (and the new `/tmp`) accepts writes. The jailed process gets its
    own session, so it has no controlling terminal.
    """
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        raise ArmError("bubblewrap (`bwrap`) is not on PATH; a run needs it for isolation")
    out = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    for path in (str(home or Path.home()), *JAIL_HIDDEN):
        out += ["--tmpfs", path]
    for path in JAIL_KEPT:
        if Path(path).is_dir():
            out += ["--ro-bind", path, path]
    for bind in binds:
        out += ["--ro-bind", str(bind), str(bind)]
    if writable is not None:
        out += ["--bind", str(writable), str(writable)]
    out += ["--new-session", "--die-with-parent"]
    out += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup-try"]
    if not network:
        out.append("--unshare-net")
    out += ["--chdir", str(chdir or "/")]
    return [*out, "--", *argv]


def jail(launch: Launch, root: Path, binds: list[Path], home: Path | None = None) -> Launch:
    """Wrap a launch so that it can write only inside `root`. It keeps the network."""
    argv = jail_command(launch.argv, binds, writable=root, chdir=root / "work", home=home)
    return Launch(argv, launch.env, launch.stdin, launch.plugin_root)
