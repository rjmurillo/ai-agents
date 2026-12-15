"""Check the task and split files of a report against the hashes of the freeze.

A frozen protocol records the sha256 of `tasks.json` and `splits.json` in its `frozen`
block. A report or a replication summary scores the rows with the files given to the
command. If those files differ from the frozen ones, the tables and the gate line change
while the report still cites the freeze commit. `freeze_problems` finds that. Both
`wv_report` and `wv_replicate` call it. A draft protocol has no freeze: it gets no
problem here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import wv_freeze
from .wv_report_gate import is_frozen

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_types import Doc

TASKS_KEY = f"{wv_freeze.PACKAGE}/tasks.json"
SPLITS_KEY = f"{wv_freeze.PACKAGE}/splits.json"
SHORT = 12


def freeze_problems(label: str, cfg: Doc, tasks_path: Path, splits_path: Path | None) -> list[str]:
    """Compare the task and split files with the hashes of a frozen protocol.

    `splits_path` is None when the command reads no splits file.

    Returns:
        One line per problem: no `frozen` block, protocol fields whose digest differs
        from `frozen.protocol` (or a missing value), no hash for a file, or a file whose
        sha256 differs from the hash of the freeze. Empty for a draft protocol.
    """
    if not is_frozen(cfg):
        return []
    block = cfg.get("frozen")
    if not block:
        return [f"run {label!r}: the protocol is frozen but has no `frozen` block"]
    held = block.get("files") or {}
    found = []
    have, want_protocol = wv_freeze.fields_digest(cfg), block.get("protocol")
    if want_protocol != have:
        found.append(
            f"run {label!r}: the protocol fields have digest {have[:SHORT]}, "
            f"but the freeze recorded {str(want_protocol)[:SHORT] if want_protocol else 'none'}"
        )
    pairs = [(TASKS_KEY, tasks_path)] + ([(SPLITS_KEY, splits_path)] if splits_path else [])
    for key, path in pairs:
        want = held.get(key)
        if not want:
            found.append(f"run {label!r}: the `frozen` block holds no hash for {key}")
            continue
        got = wv_freeze.sha256_file(path)
        if got != want:
            found.append(
                f"run {label!r}: {key} given as {path} has sha256 {got[:SHORT]}, "
                f"but the freeze recorded {str(want)[:SHORT]}"
            )
    return found
