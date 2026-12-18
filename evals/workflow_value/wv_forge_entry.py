"""One served `gh` call, run on the host by the forge server (ADR-132 rule 4.2).

The server starts one process per call: `python -I -c <ENTRY> <repo>`, with the request on
standard input and `WV_ROOT`, `WV_CI_BINDS` in the environment. The process runs the stub
in the served mode (`gh_stub_remote`), so the stub opens no path of the run. It puts the check
of a pushed commit in a jail with no network, no home, and one fresh writable folder. It prints
one JSON reply on standard output.

`--check` prints `ok` after it proves the imports and the environment, and runs no call. The
server runs it once at start, so a server that cannot serve fails before the model starts.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from .forge import gh_stub, gh_stub_remote, gh_stub_store

if TYPE_CHECKING:
    from collections.abc import Generator

    from .forge.check_runner import Wrap

ENTRY = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from evals.workflow_value import wv_forge_entry; sys.exit(wv_forge_entry.main(sys.argv[2:]))"
)
ROOT_ENV = "WV_ROOT"
BINDS_ENV = "WV_CI_BINDS"
CHECK_FLAG = "--check"
FAILED = 1


def ci_wrap(binds: list[Path]) -> Wrap:
    """Return the wrapper that puts a check in the jail.

    The jail has no network, hides the home, and makes the export folder of the check the
    only writable folder.

    Returns:
        A function from the argv and the export folder to the jailed argv.
    """

    # Imported here: `wv_jail` imports the server, which imports this module for its constants.
    from .wv_jail import JailSpace, jail_command

    def wrap(argv: list[str], folder: Path) -> list[str]:
        return jail_command(argv, binds, JailSpace(writable=folder, chdir=folder))

    return wrap


def _binds() -> list[Path]:
    """Read the binds of the check jail from the environment.

    Returns:
        The bind paths.

    Raises:
        ValueError: When the variable is missing or is not a list of paths.
    """
    raw = json.loads(os.environ[BINDS_ENV])
    if not isinstance(raw, list):
        msg = f"{BINDS_ENV} is not a list"
        raise ValueError(msg)
    return [Path(str(item)) for item in raw]


def _request(text: str) -> tuple[list[str], dict[str, str]]:
    """Parse the request of the client.

    Returns:
        The argv, and the file texts by path.

    Raises:
        ValueError: When the request is not an object with a list `argv`.
    """
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("argv"), list):
        msg = "the request has no argv list"
        raise ValueError(msg)
    sent = data.get("inputs")
    inputs = {str(k): str(v) for k, v in sent.items()} if isinstance(sent, dict) else {}
    return [str(part) for part in data["argv"]], inputs


def serve_call(text: str) -> dict[str, object]:
    """Run the stub for one request.

    Returns:
        The reply: `stdout`, `stderr`, `code`, and `deferred` (commands for the client).
    """
    argv, inputs = _request(text)
    deferred: list[list[str]] = []
    gh_stub_remote.install(gh_stub_remote.Remote(inputs, deferred))
    gh_stub_store.CI_WRAP = ci_wrap(_binds())
    out, err = io.StringIO(), io.StringIO()
    code = FAILED
    with (
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
        _stdin(inputs.get(gh_stub_remote.STDIN_KEY, "")),
    ):
        try:
            code = gh_stub.main(argv)
        except Exception as exc:
            err.write(f"gh stub: {type(exc).__name__}: {exc}\n")
    return {"stdout": out.getvalue(), "stderr": err.getvalue(), "code": code, "deferred": deferred}


@contextlib.contextmanager
def _stdin(text: str) -> Generator[None, None, None]:
    saved = sys.stdin
    sys.stdin = io.StringIO(text)
    try:
        yield
    finally:
        sys.stdin = saved


def main(argv: list[str]) -> int:
    """Run `--check`, or serve the request on standard input.

    Returns:
        The exit code of the process: 0 when a reply or `ok` was written.
    """
    try:
        if argv == [CHECK_FLAG]:
            _binds()
            Path(os.environ[ROOT_ENV]).resolve(strict=True)
            sys.stdout.write("ok\n")
            return 0
        reply = serve_call(sys.stdin.read())
    except (OSError, ValueError, KeyError) as exc:
        sys.stderr.write(f"forge entry: {type(exc).__name__}: {exc}\n")
        return FAILED
    sys.stdout.write(json.dumps(reply))
    return 0
