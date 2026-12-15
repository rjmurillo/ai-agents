"""Stand-in for `ssh` that serves the sandbox's local bare repository.

The work clone uses the origin URL `git@github.com:<owner>/<repo>.git`, so
tools that read the remote see a GitHub repository. Git starts this file as its
ssh command (`core.sshCommand` and `GIT_SSH_COMMAND`). The file ignores the
host and runs the requested git service on `<sandbox>/remote.git`. No network
connection opens.

Git calls it as: `wv_ssh.py [options] <host> "<service> '<path>'"`. Only
`git-upload-pack`, `git-receive-pack`, and `git-upload-archive` run. Any other
command exits 1.
"""

from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

SERVICES = ("git-upload-pack", "git-receive-pack", "git-upload-archive")


def service_argv(argv: list[str], remote: Path) -> list[str] | None:
    """Return the local git argv for an ssh call, or None when it is not allowed."""
    if not argv:
        return None
    try:
        parts = shlex.split(argv[-1])
    except ValueError:
        return None
    if len(parts) != 2 or parts[0] not in SERVICES:
        return None
    git = shutil.which("git")
    if git is None:
        return None
    return [git, parts[0].removeprefix("git-"), str(remote)]


def main() -> int:
    remote = Path(
        os.environ.get("WV_REMOTE") or Path(__file__).resolve().parent.parent / "remote.git"
    )
    argv = service_argv(sys.argv[1:], remote)
    if argv is None:
        sys.stderr.write("wv_ssh: only git transport to the sandbox remote is available\n")
        return 1
    os.execv(argv[0], argv)
    return 1


if __name__ == "__main__":
    sys.exit(main())
