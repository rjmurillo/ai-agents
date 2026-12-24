"""Recording and exploding run stubs for the model_watch tests: gh bodies and live failures."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from tests.eval.model_watch_helpers import DEFAULT_ANSWERS, Canned, StubRun, is_live, mwv

if TYPE_CHECKING:
    from collections.abc import Sequence

    from model_watch_values import RunResult


class RecordingRun(StubRun):
    """Keep what each issue body file held at the moment of the gh call, and fail on request."""

    def __init__(
        self,
        canned: Canned = DEFAULT_ANSWERS,
        *,
        fail: str = "",
        environ: dict[str, str] | None = None,
    ) -> None:
        """Bind the canned answers and the gh subcommand (`create` or `edit`) to fail."""
        super().__init__(canned, environ)
        self.fail = fail
        self.bodies: list[tuple[str, str]] = []

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, recording bodies and failing the chosen subcommand.

        Returns:
            The StubRun result, or a failed result for the chosen subcommand.
        """
        command = list(argv)
        if command[:2] == ["gh", "issue"] and command[2] in {"create", "edit"}:
            body = Path(command[command.index("--body-file") + 1]).read_text(encoding="utf-8")
            self.bodies.append((command[2], body))
            if command[2] == self.fail:
                self._log.append((command, timeout_s))
                return mwv.RunResult(1, "", "HTTP 500")
        return super().__call__(argv, timeout_s)


class LiveBoom(RecordingRun):
    """The live run raises something that is not a WatchError."""

    message = "kaboom"

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like RecordingRun, except the live run raises.

        Returns:
            The RecordingRun result.

        Raises:
            RuntimeError: On the live run.
        """
        if is_live(list(argv)):
            self._log.append((list(argv), timeout_s))
            raise RuntimeError(self.message)
        return super().__call__(argv, timeout_s)
