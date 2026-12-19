# taste-lint: ignore file-size, one table of how each harness starts in each arm.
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
sandbox folder is writable. The jail has its own network namespace and no resolver.
Its one route out is the relay of `wv_relay.py` to the provider endpoint, which must
be plain `http`.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, NamedTuple

from .wv_assets import PLUGIN, Assets, build_assets
from .wv_assets import run_setup as _run
from .wv_jail import JailSpace, check_hidden, jail, jail_binds, jail_command
from .wv_rollouts import Rollouts, rollout_files
from .wv_types import HarnessError

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_forge_server import ForgePlan
    from .wv_relay import RelayPlan

# `Assets` and `build_assets` live in `wv_assets.py`, the jail in `wv_jail.py`, and the
# rollout lister in `wv_rollouts.py`. Callers keep reaching them here.
__all__ = [
    "Assets",
    "JailSpace",
    "Rollouts",
    "build_assets",
    "check_hidden",
    "jail",
    "jail_binds",
    "jail_command",
    "rollout_files",
]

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
    """What to execute for one run.

    `relay` is the egress plan of the run. `wv_run_exec.execute` holds it open while the
    process runs, and `jail` starts the process behind its in-jail launcher.
    """

    argv: list[str]
    env: dict[str, str]
    stdin: str | None
    plugin_root: str | None
    relay: RelayPlan | None = None
    forge: ForgePlan | None = None


class RunSpec(NamedTuple):
    """The values that pick one run of one arm: arm, model, effort, prompt, ssh command.

    `base_url` is the provider URL the arm receives. It is empty when the arm talks to the
    registered endpoint itself. A jailed run gets the in-jail relay URL here.
    """

    arm: str
    model: str
    effort: str
    prompt: str
    ssh: str
    base_url: str = ""


def write_gh_launcher(root: Path, python: str) -> None:
    """Write `<root>/bin/gh`, the client of the forge server, which runs from the copy beside it.

    The client holds no record. It sends each call to the server on the host, over the socket
    that the jail mounts (`wv_forge_server.JAIL_DIR`).
    """
    launcher = root / "bin" / "gh"
    launcher.write_text(
        f"#!{python}\n"
        "import os\nimport sys\n"
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
        "from forge import gh_client\n"
        "sys.exit(gh_client.main())\n",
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
    endpoint = spec.base_url or endpoint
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


class SetupSteps:
    """Run the Codex toolkit setup steps of one sandbox in the jail.

    The steps run code of the export (`codex plugin add`, `install_agents.py`), so they get
    the boundary of the run: the filesystem read-only, the hidden home, the sandbox writable,
    no network (`--unshare-net`), and an environment that holds no provider key. Measured
    on 2026-12-18 with codex-cli 0.179.0: the two `codex plugin` steps and `install_agents.py`
    exit 0 in this jail.
    """

    def __init__(self, env: dict[str, str], root: Path, assets: Assets) -> None:
        self._env = env
        self._root = root
        self._binds = jail_binds(assets, "toolkit")

    def run(self, argv: list[str]) -> str:
        """Run one step and return its standard output.

        Returns:
            The standard output of the step.
        """
        bin_dir = self._root / "bin"
        space = JailSpace(
            writable=self._root,
            chdir=self._root,
            locked=(bin_dir,) if bin_dir.is_dir() else (),
        )
        wrapped = jail_command(argv, self._binds, space)
        return _run(wrapped, env=self._env, cwd=self._root)


def codex_launch(spec: RunSpec, root: Path, assets: Assets) -> Launch:
    """Build the Codex launch for one arm. The toolkit arm installs the plugin first.

    Returns:
        The launch.

    Raises:
        HarnessError: When the arm is unknown or the plugin cache is empty.
    """
    arm = spec.arm
    endpoint, key = provider()
    endpoint = spec.base_url or endpoint
    codex_home = root / "codex-home"
    codex_home.mkdir(exist_ok=True)
    (codex_home / "config.toml").write_text(
        codex_config(spec.model, spec.effort, endpoint), encoding="utf-8"
    )
    env = base_env(root, assets, spec.ssh)
    env["CODEX_HOME"] = str(codex_home)
    setup_env = dict(env)
    env[PROVIDER_KEY_ENV] = key
    plugin_root: str | None = None
    if arm == "toolkit":
        steps = SetupSteps(setup_env, root, assets)
        steps.run(["codex", "plugin", "marketplace", "add", str(assets.export)])
        steps.run(["codex", "plugin", "add", f"{PLUGIN}@{CODEX_MARKETPLACE}"])
        cache = codex_home / "plugins" / "cache" / CODEX_MARKETPLACE / PLUGIN
        versions = sorted(p for p in cache.iterdir() if p.is_dir()) if cache.is_dir() else []
        if not versions:
            msg = f"codex plugin cache is empty: {cache}"
            raise HarnessError(msg)
        plugin_root = str(versions[-1])
        steps.run([assets.python, "-I", str(versions[-1] / "install_agents.py"), "--user"])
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
