"""How a harness child that can act is confined: `Skill`, `Edit`, `Write`, and `Bash` (issue #8416).

The child holds a model credential and runs with no one to approve a call. Each layer
closes a path that `probe.py` showed open under the read-only settings:

- File tools run in the CLI process. The read and write blocks stop them outside the
  workspace, and no grant in a skill or project file lifts either block.
- Shell commands run in the CLI's sandbox. They write only in the workspace and a temp
  folder. They read those two and `_SYSTEM_PATHS`. An allowlist, because the default
  hides home folders but leaves `/tmp`, with the workspaces of other runs, open.
- The temp folder is new for each run. The CLI's default, `/tmp/claude-<uid>`, is open to
  the shell and holds the files of every other session of the same user.
- Shell commands reach no host. By the docs, `strictAllowlist` also ignores a list in
  project settings. No probe row tests that key alone, because the child could not write
  a project settings file.
- The CLI process keeps the credential for its own calls. The sandbox removes its
  variables from each command and hides the processes outside.
- `dontAsk` denies every call that no rule here allows.

The Claude Code docs say Bash sandboxing "isn't a security boundary", and name a command
that is rerun outside it as one way around. `allowUnsandboxedCommands` is off here, and
the probe asks for such a rerun. This confines a model that runs evals from this
repository. It is not a place to run a hostile skill or fixture: use a container or a
virtual machine for one.
"""

from __future__ import annotations

import json
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from _claude_cli import CREDENTIAL_ENV_NAMES

from .confinement import Policy
from .provider import PROVIDER_LABEL

if TYPE_CHECKING:
    from collections.abc import Generator

__all__ = [
    "ACTING_TOOLS",
    "CREDENTIAL_ENV_NAMES",
    "SANDBOXED",
    "TEMP_ROOT",
    "private_temp",
    "refuse_unproven_host",
]

#: Where the CLI keeps its shared temp folder on Linux, whatever the platform default is.
TEMP_ROOT = Path("/", "tmp")

#: Tools that change files, run commands, or load a skill that can ask for both.
ACTING_TOOLS = frozenset({"Bash", "Edit", "Skill", "Write"})

#: What a command may read besides the workspace: programs, libraries, certificates.
#: `/etc/passwd` is not here, so a command that looks up a user name fails.
_SYSTEM_PATHS = (
    "/usr",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/etc/ssl",
    "/etc/alternatives",
    "/etc/ld.so.cache",
)

_SETTINGS = {
    "disableAllHooks": True,
    "disableSkillShellExecution": True,
    "permissions": {
        "blockReadsOutsideWorkingDirectories": True,
        "blockWritesOutsideWorkingDirectories": True,
        "disableBypassPermissionsMode": "disable",
    },
    "sandbox": {
        "enabled": True,
        # Without this key the CLI runs commands unconfined when bwrap is missing.
        "failIfUnavailable": True,
        "allowUnsandboxedCommands": False,
        "autoAllowBashIfSandboxed": True,
        "filesystem": {"denyRead": ["/"], "allowRead": list(_SYSTEM_PATHS)},
        "network": {"allowedDomains": [], "strictAllowlist": True},
        "credentials": {
            "envVars": [{"name": name, "mode": "deny"} for name in sorted(CREDENTIAL_ENV_NAMES)]
        },
    },
}

#: The floor is the version the probe ran on. An older CLI ignores a key it does not
#: know without an error, and the docs do not date every key above.
SANDBOXED = Policy(
    json.dumps(_SETTINGS, separators=(",", ":")),
    (2, 1, 358),
    ("--permission-mode", "dontAsk", "--allowedTools", ",".join(sorted(ACTING_TOOLS))),
)


@contextmanager
def private_temp(*, enabled: bool) -> Generator[dict[str, str]]:
    """Give a sandboxed run a temp folder that no other session shares.

    It sits right under `/tmp`, not under `TMPDIR`: by the docs, the CLI swaps a long
    path for its default, which is the shared folder.

    Yields:
        The environment entry that points the CLI at it, or nothing for other runs.
    """
    if not enabled or sys.platform != "linux":
        yield {}
        return
    with tempfile.TemporaryDirectory(prefix="eval-tmp-", dir=TEMP_ROOT) as folder:
        yield {"TMPDIR": folder}


def refuse_unproven_host(env: dict[str, str], profile: Path) -> None:
    """Refuse a host or login that the probe did not cover, before a process starts.

    Raises:
        RuntimeError: The platform is not Linux, or the child would use the operator's
            own config directory, which holds a stored login and stays partly writable.
    """
    if sys.platform != "linux":
        reason = f"run on Linux only, where the sandbox was probed, not on {sys.platform}"
    elif env.get("CLAUDE_CONFIG_DIR") != str(profile):
        reason = "need a gateway or token credential, not the CLI's own stored login"
    else:
        return
    message = f"{PROVIDER_LABEL} harness runs with {', '.join(sorted(ACTING_TOOLS))} {reason}"
    raise RuntimeError(message)
