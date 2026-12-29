"""The temp folder of one `--agent` pass.

The aggregate reads the run traces after the host ends, so the pass sends `--keep-temp`, and the
host then leaves one `claude-eval-*` folder per run. This module gives the host a private temp
folder, moves the traces to `--out`, and deletes the folder.
"""

from __future__ import annotations

import json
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
RESULT = "result.json"


def _json_path(path: Path) -> bytes:
    """*path* as the host writes it inside a JSON string."""
    return json.dumps(str(path), ensure_ascii=False).encode()


def _save_traces(box: Path, out: Path) -> None:
    """Copy each trace to `<out>/traces/<run folder>.jsonl` and point `result.json` at the copy.

    Raises:
        OSError: A copy or the change of `result.json` failed. `result.json` is then unchanged.
    """
    saved = {}
    for trace in sorted(box.glob("claude-eval-*/out/trace.jsonl")):
        target = out / TRACES / f"{trace.parents[1].name}.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(trace, target)
        saved[_json_path(trace)] = _json_path(target)
    result = out / RESULT
    if not saved or not result.is_file():
        return
    data = result.read_bytes()
    for old, new in saved.items():
        data = data.replace(old, new)
    part = out / f"{RESULT}.part"
    part.write_bytes(data)
    part.replace(result)


@contextmanager
def host_temp(out: Path) -> Generator[None]:
    """Point `TMPDIR` at a private folder, then save the traces to *out* and delete the folder.

    The folder stays in the system temp folder. Under *out*, a run could read a `CLAUDE.md` of a
    parent folder. When the traces cannot be saved, the folder holds the only copy, so it stays
    and its path goes to stderr. Neither failure changes the exit code of a paid pass.
    """
    before = os.environ.get("TMPDIR")
    # No automatic delete, so a kept folder also outlives the process.
    temp = tempfile.TemporaryDirectory(
        prefix="agent-eval-", ignore_cleanup_errors=True, delete=False
    )
    box = Path(temp.name)
    os.environ["TMPDIR"] = temp.name
    try:
        yield
    finally:
        if before is None:
            del os.environ["TMPDIR"]
        else:
            os.environ["TMPDIR"] = before
        try:
            _save_traces(box, out)
        except OSError as err:
            print(f"FAILED: cannot save the traces, kept {box}: {err}", file=sys.stderr)
        else:
            temp.cleanup()
            if box.exists():
                print(f"FAILED: cannot delete {box}", file=sys.stderr)
