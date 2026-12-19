"""The served mode of the gh stub. Standard library only.

In the harness, the stub does not run as the agent. The forge server (`wv_forge_server.py`)
runs it on the host, one process per call, and the thin client `gh_client.py` runs in the jail.
Work that touches the files of the run happens in the client. The server never opens a path the
run named. A call that needs a file gets its text from the request (`inputs`), keyed by the path
as the run wrote it. A call that needs a command in the clone of the run (`gh pr checkout`) hands
the argv back to the client (`deferred`).

`STATE.remote` is None when the stub runs as a plain program, as the unit tests of the stub run it.
"""

from __future__ import annotations

from typing import NamedTuple

STDIN_KEY = "-"


class Remote(NamedTuple):
    """What the client sent for one call: file texts by path, and a place for deferred commands."""

    inputs: dict[str, str]
    deferred: list[list[str]]

    def read(self, path: str) -> str:
        """Return the text the client sent for `path`.

        Returns:
            The text that the client sent for `path`.

        Raises:
            FileNotFoundError: When the client sent no text for `path`. The server opens nothing.
        """
        if path not in self.inputs:
            raise FileNotFoundError(2, "No such file or directory", path)
        return self.inputs[path]

    def defer(self, argv: list[str]) -> None:
        """Ask the client to run `argv` in the clone after it prints the reply."""
        self.deferred.append(argv)


class State:
    """The served mode of this process: the remote of the call being served, or None."""

    remote: Remote | None = None


STATE = State()


def install(remote: Remote | None) -> None:
    """Set the served mode for this process. The entry of the server calls it once."""
    STATE.remote = remote
