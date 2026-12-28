"""The bubblewrap sandbox that holds one worker copy.

It has no network and no host environment. The only host paths inside are
system files, one Python environment, the tools below, and two scratch folders.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import urlsplit

from scripts.cradle import gh_stub
from scripts.cradle.proxy import Upstream
from scripts.oneshot_cases import relay
from scripts.oneshot_cases.sandbox import LOOPBACK, SANDBOX_TMP, python_root, run_process
from scripts.oneshot_cases.socket_filter import guarded

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

WORK = "/work"
HOME = "/home/worker"
TOOLS = "/opt/cradle"
SOCKET = f"{TOOLS}/gateway.sock"
PORT = 8080
#: The parts of /etc that programs need. The rest describes the host.
SYSTEM_FILES = ("ld.so.cache", "ssl", "alternatives", "nsswitch.conf", "localtime")
#: What keeps the worker in. ``check_sandbox`` tries the same flags.
WALLS = (
    *("bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--clearenv"),
    *("--die-with-parent", "--new-session", "--cap-drop", "ALL"),
    *("--hostname", "cradle"),
)
CHECK_SECONDS = 60.0
#: The CLI needs a token to start. The proxy replaces this one.
PLACEHOLDER = "cradle-holds-no-token"


class CradleError(RuntimeError):
    """The host cannot run a worker copy: a tool, a credential, or an input is missing."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class Sandbox(NamedTuple):
    """One worker copy's box. ``socket`` leads to the proxy."""

    venv: Path
    workspace: Path
    home: Path
    socket: Path
    gh_answers: Path

    def argv(self, command: Sequence[str]) -> list[str]:
        """Wrap a command.

        Returns:
            The command line that runs ``command`` inside the sandbox.
        """
        python = f"{self.venv}/bin/python"
        argv = list(WALLS)
        for link in ("bin", "sbin", "lib", "lib64"):
            argv += ["--symlink", f"usr/{link}", f"/{link}"]
        argv += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", SANDBOX_TMP]
        for name in SYSTEM_FILES:
            argv += ["--ro-bind-try", f"/etc/{name}", f"/etc/{name}"]
        for mount in ("/usr", str(python_root(self.venv)), str(self.venv)):
            argv += ["--ro-bind", mount, mount]
        argv += ["--ro-bind", relay.__file__, f"{TOOLS}/relay.py"]
        argv += ["--ro-bind", str(gh_stub.__file__), f"{TOOLS}/gh_stub.py"]
        argv += ["--ro-bind", str(self.gh_answers), f"{TOOLS}/gh.json"]
        for tool in ("claude", "uv"):
            argv += ["--ro-bind", find_tool(tool), f"{TOOLS}/bin/{tool}"]
        argv += ["--ro-bind", str(self._gh()), f"{TOOLS}/bin/gh"]
        for name, line in self._accounts().items():
            made = self.gh_answers.with_name(name)
            made.write_text(line, encoding="utf-8")
            argv += ["--ro-bind", str(made), f"/etc/{name}"]
        argv += ["--bind", str(self.socket), SOCKET]
        argv += ["--bind", str(self.workspace), WORK, "--bind", str(self.home), HOME]
        for name, value in self._environment().items():
            argv += ["--setenv", name, value]
        bridge = [python, f"{TOOLS}/relay.py", SOCKET, str(PORT)]
        return guarded([*argv, "--chdir", WORK, "--", *bridge, *command])

    def _gh(self) -> Path:
        """Write the ``gh`` launcher next to its answers.

        Returns:
            The launcher.
        """
        launcher = self.gh_answers.with_name("gh")
        launcher.write_text(
            f'#!/bin/sh\nexec "{self.venv}/bin/python" {TOOLS}/gh_stub.py "$@"\n', encoding="utf-8"
        )
        launcher.chmod(0o755)
        return launcher

    @staticmethod
    def _accounts() -> dict[str, str]:
        """Name the user ``worker``, so no record shows who owns the host.

        Returns:
            The text of each account file.
        """
        user, group = os.getuid(), os.getgid()
        return {
            "passwd": f"worker:x:{user}:{group}::{HOME}:/bin/sh\n",
            "group": f"worker:x:{group}:\n",
        }

    def _environment(self) -> dict[str, str]:
        return {
            "HOME": HOME,
            "LANG": "C.UTF-8",
            "PATH": f"{TOOLS}/bin:{self.venv}/bin:/usr/bin:/bin",
            "PYTHONDONTWRITEBYTECODE": "1",
            "UV_OFFLINE": "1",
            "UV_NO_SYNC": "1",
            "UV_PROJECT_ENVIRONMENT": str(self.venv),
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
            "ANTHROPIC_AUTH_TOKEN": PLACEHOLDER,
            "CLAUDE_CONFIG_DIR": f"{HOME}/.claude",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        }


def find_tool(name: str) -> str:
    """Find a host tool.

    Returns:
        Its path, with each symlink followed.

    Raises:
        CradleError: The tool is not on PATH.
    """
    found = shutil.which(name)
    if found is None:
        message = f"{name} is not on PATH"
        raise CradleError(message)
    return str(Path(found).resolve())


def host_environment() -> dict[str, str]:
    """The sandbox can read this in ``/proc/1/environ``, so it says nothing about the host.

    Returns:
        The environment for bwrap and for the host's own git calls.
    """
    return {"PATH": os.defpath}


def check_sandbox() -> None:
    """Make an empty sandbox, so a host that cannot do it fails before the run starts.

    Raises:
        CradleError: There is no bubblewrap, or it cannot make the sandbox here.
    """
    try:
        argv = guarded([*WALLS, "--ro-bind", "/", "/", "true"])
    except ValueError as exc:
        raise CradleError(str(exc)) from exc
    code, _, stderr, detail = run_process(
        argv, Path.cwd(), host_environment(), timeout=CHECK_SECONDS
    )
    if code != 0:
        message = f"bubblewrap cannot make the sandbox here: {detail}: {stderr.strip()[-300:]}"
        raise CradleError(message)


def read_upstream(environ: Mapping[str, str]) -> Upstream:
    """Find the model gateway that ``claudex`` and the factory use on this machine.

    Returns:
        The gateway and its token.

    Raises:
        CradleError: The environment names no local gateway or no token.
    """
    try:
        url = urlsplit(environ.get("ANTHROPIC_BASE_URL", "").strip())
        port = url.port or 80
    except ValueError as exc:
        message = f"ANTHROPIC_BASE_URL is not a URL: {exc}"
        raise CradleError(message) from exc
    token = environ.get("ANTHROPIC_AUTH_TOKEN", "").strip()
    if not token or url.scheme != "http" or url.hostname not in LOOPBACK:
        message = (
            "set ANTHROPIC_BASE_URL to the local hub, such as http://127.0.0.1:8319, and "
            "ANTHROPIC_AUTH_TOKEN to its token. The hub's settings.json has both"
        )
        raise CradleError(message)
    host = "127.0.0.1" if url.hostname == "localhost" else str(url.hostname)
    return Upstream(host, port, url.path.rstrip("/"), token)
