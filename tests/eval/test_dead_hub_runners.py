"""A gateway that is down, once per eval runner on the `claude-cli` cell (issue #7650).

Many runners store a failed call as a row and print a count only. The cause
must still reach the operator, so each run says once on stderr which host
gave no answer, and starts no `claude` process.
"""

from __future__ import annotations

import contextlib
import socket
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.eval import test_transport_record_runners as runners
from tests.eval._cli_transport_test_support import _claude_cli, _cli_transport
from tests.eval._gateway_test_support import GATEWAY_TOKEN
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

gateway_check = sys.modules["eval_transport.gateway_check"]
_REAL_CHECK = gateway_check.require_reachable_gateway

hub_run = runners.hub_run

_NO_RESULT = (
    pytest.fail.Exception,
    gateway_check.GatewayUnusableError,
    FileNotFoundError,
    StopIteration,
    ValueError,
)


@pytest.fixture
def dead_hub(hub_run: pytest.MonkeyPatch) -> str:
    """Point the shell of `hub_run` at a port where nothing listens.

    Returns:
        The host and port of the dead gateway.
    """
    with socket.create_server(("127.0.0.1", 0)) as server:
        host = f"127.0.0.1:{server.getsockname()[1]}"
    for name in ("HTTP_PROXY", "ALL_PROXY"):
        hub_run.delenv(name, raising=False)
        hub_run.delenv(name.lower(), raising=False)
    hub_run.setenv("ANTHROPIC_BASE_URL", f"http://{host}")
    hub_run.setattr(gateway_check, "_FAULTS", {})
    hub_run.setattr(gateway_check, "_PRINTED", set())
    hub_run.setattr(_claude_cli, "require_reachable_gateway", _REAL_CHECK)
    return host


@pytest.mark.parametrize("run", runners.RUNNERS, ids=lambda run: run.__name__.strip("_"))
def test_a_dead_hub_is_named_once_on_stderr(
    run: Callable[[runners.Case], dict],
    dead_hub: str,
    hub_run: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    started: list[str] = []
    process = _cli_transport.subprocess
    fake_run = process.run

    def watch(argv: list[str], **kwargs: str | float | dict[str, str] | None):
        started.append(Path(argv[0]).name)
        return fake_run(argv, **kwargs)

    hub_run.setattr(process, "run", watch)
    # What a runner leaves behind is its own affair: some write failed rows, some
    # stop with no result file for the case to read.
    with contextlib.suppress(*_NO_RESULT):
        run(runners.Case(tmp_path, hub_run))
    said = capsys.readouterr().err

    expect_equal(said.count(f"ERROR: Claude gateway network error: no answer from {dead_hub} "), 1)
    expect("error: Claude gateway" not in said, "the adapter repeats the cause for each call")
    expect("(connection refused)" in said, "the failure class is missing")
    expect("claude" not in started, "a claude process started")
    expect(GATEWAY_TOKEN not in said, "GATEWAY_TOKEN is in said")
