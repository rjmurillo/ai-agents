#!/usr/bin/env python3
"""Hold one gate's stdout so ``pre_pr.py --compact`` prints only what failed.

Under ``--compact`` (the pre-push hook, issue #6734) a gate that proves its
contract prints nothing. :class:`HeldOutput` holds one gate's stdout so the
runner can drop it on PASS or an already-run SKIP and release it, file and line
included, when the gate fails.
"""

from __future__ import annotations

import contextlib
import sys
import tempfile
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator
    from types import TracebackType

#: Seconds a held gate may run before its name is printed anyway.
SLOW_AFTER_SECONDS = 30.0
_BUFFER_BYTES = 64 * 1024


@contextlib.contextmanager
def _spool() -> Generator[tempfile.SpooledTemporaryFile[str], None, None]:
    """Keep small output in memory and close any spill file after the verdict.

    Yields:
        A text stream that preserves the gate's line endings.
    """
    with tempfile.SpooledTemporaryFile(
        max_size=_BUFFER_BYTES, mode="w+", encoding="utf-8", errors="surrogatepass", newline=""
    ) as stream:
        yield stream


class HeldOutput:
    """Keep stdout until the runner decides whether to print it.

    When disabled, stdout passes through. A serial gate's child can also
    write directly to the inherited descriptor before the gate header.
    Exceptions release all held output. A slow gate prints its name before
    the hook timeout because SIGKILL would otherwise erase the only clue.
    """

    def __init__(self, enabled: bool, label: str = "") -> None:
        self._label = label
        self._stdout = sys.stdout
        self._files = contextlib.ExitStack()
        self._buffer = self._files.enter_context(_spool()) if enabled else None
        self._redirect = (
            contextlib.redirect_stdout(self._buffer) if self._buffer is not None else None
        )
        self._timer: threading.Timer | None = None

    def _announce_slow(self) -> None:
        self._stdout.write(f"[SLOW] {self._label} still running after {SLOW_AFTER_SECONDS:g}s\n")
        self._stdout.flush()

    def __enter__(self) -> HeldOutput:
        if self._redirect is not None:
            self._redirect.__enter__()
            self._timer = threading.Timer(SLOW_AFTER_SECONDS, self._announce_slow)
            self._timer.daemon = True
            try:
                self._timer.start()
            except (RuntimeError, OSError):
                self._timer = None
                self._stdout.write(f"[RUNNING] {self._label} (slow timer unavailable)\n")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer.join()
        if self._redirect is not None:
            self._redirect.__exit__(exc_type, exc, traceback)
        if exc_type is not None:
            # A gate that exits the process (SystemExit) or is interrupted never
            # reaches the caller's release, so its output is written here.
            self.release()

    def release(self, *, quiet: bool = False) -> None:
        """Close the spool and print its contents unless the gate is quiet."""
        with self._files:
            if not quiet and self._buffer is not None:
                self._buffer.seek(0)
                while chunk := self._buffer.read(_BUFFER_BYTES):
                    self._stdout.write(chunk)
