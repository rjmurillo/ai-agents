"""Check the inputs of a report: the freeze hashes, the model of each row, and the slots.

A frozen protocol records the sha256 of `tasks.json` and `splits.json` in its `frozen`
block. A report or a replication summary scores the rows with the files given to the
command. If those files differ from the frozen ones, the tables and the gate line change
while the report still cites the freeze commit. `freeze_problems` finds that; a draft
protocol has no freeze and gets no problem from it. `model_problems` refuses rows of a
model the protocol does not register, for a draft too. `input_problems` runs the checks
in order and stops at the first that finds a problem.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, NamedTuple

from . import wv_freeze
from .wv_records import row_protocol_problems
from .wv_report_gate import is_frozen
from .wv_slot_check import slot_problems

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_types import Doc

TASKS_KEY = f"{wv_freeze.PACKAGE}/tasks.json"
SPLITS_KEY = f"{wv_freeze.PACKAGE}/splits.json"
SHORT = 12


class InputPaths(NamedTuple):
    """The task and splits files and the hash of the protocol snapshot."""

    tasks: Path
    splits: Path | None
    protocol_sha256: str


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


def model_problems(label: str, rows: list[Doc], cfg: Doc) -> list[str]:
    """Compare the `requested_model` of each row with the model the protocol registers.

    The check applies to a draft and to a frozen protocol alike: both register the
    models. A harness that the protocol does not list is left to `slot_problems`.

    Returns:
        One line per harness with rows of another model or with no `requested_model`:
        the count of those rows, the registered model, and the models found.
    """
    found = []
    registered = cfg.get("harnesses") or {}
    for harness in sorted({str(r["harness"]) for r in rows if r.get("harness") in registered}):
        want = registered[harness].get("model")
        seen = Counter(r.get("requested_model") for r in rows if r.get("harness") == harness)
        bad = {model: n for model, n in seen.items() if model != want}
        if bad:
            names = ", ".join(
                f"{model or 'none'} ({n})" for model, n in sorted(bad.items(), key=str)
            )
            found.append(
                f"run {label!r}: {sum(bad.values())} {harness} rows have requested_model "
                f"{names}, but the protocol registers {want}"
            )
    return found


def input_problems(
    label: str,
    rows: list[Doc],
    cfg: Doc,
    tasks: Doc,
    paths: InputPaths,
) -> list[str]:
    """Run the input checks in order and stop at the first that finds a problem.

    `paths.splits` is None when the report reads no splits file.

    Returns:
        The lines of the first failed check, or an empty list.
    """
    return (
        freeze_problems(label, cfg, paths.tasks, paths.splits)
        or row_protocol_problems(label, rows, paths.protocol_sha256, cfg)
        or model_problems(label, rows, cfg)
        or slot_problems(label, rows, cfg, tasks)
    )
