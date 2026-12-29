"""The temp folder of one `--agent` pass.

The aggregate reads the run traces after the host ends, so the pass sends `--keep-temp`, and the
host then leaves one `claude-eval-*` folder per run. This module gives the host a private temp
folder and deletes it after the aggregate is stored.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator

TRACES = "traces"


def _save_traces(box: Path, out: Path) -> None:
    """Copy each run trace to `<out>/traces/<run folder>.jsonl`. Report a failed copy."""
    for trace in sorted(box.glob("claude-eval-*/out/trace.jsonl")):
        target = out / TRACES / f"{trace.parents[1].name}.jsonl"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(trace, target)
        except OSError as err:
            print(f"FAILED: cannot save {trace}: {err}", file=sys.stderr)


@contextmanager
def host_temp(out: Path) -> Generator[None]:
    """Point `TMPDIR` at a private folder, then save the traces to *out* and delete the folder.

    The folder stays in the system temp folder. Under *out*, a run could read a `CLAUDE.md` of a
    parent folder. A failed delete is reported and does not fail a paid pass.
    """
    before = os.environ.get("TMPDIR")
    box = tempfile.TemporaryDirectory(prefix="agent-eval-", ignore_cleanup_errors=True)
    os.environ["TMPDIR"] = box.name
    try:
        yield
    finally:
        if before is None:
            del os.environ["TMPDIR"]
        else:
            os.environ["TMPDIR"] = before
        _save_traces(Path(box.name), out)
        box.cleanup()
        if Path(box.name).exists():
            print(f"FAILED: cannot delete {box.name}", file=sys.stderr)
