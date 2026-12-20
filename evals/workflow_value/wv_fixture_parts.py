"""Part files of one workflow-value fixture: split the file trees, merge them back, check them.

A fixture folder holds `fixture.json` and one or more part files, `files-1.json`,
`files-2.json`, and so on. Each part has the shape `{"base_files": {...}, "pr_files": {...}}`.
`split_trees` groups the paths into parts, in order, so no part passes the line limit.
`load_parts` reads the parts in number order and merges them. A path may appear once per
section across all parts.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from .wv_types import Doc, HarnessError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from .wv_types import Json

TREE_FIELDS = ("base_files", "pr_files")
PART_GLOB = "files-*.json"
PART_NAME = re.compile(r"files-(\d+)\.json")
# `split_trees` fills a part up to this many lines. A later small fix then fits.
PART_TARGET_LINES = 280
# The line limit of the repository. No part passes it.
PART_MAX_LINES = 300


def read_object(path: Path) -> Doc:
    """Read one JSON file that holds an object.

    Returns:
        The decoded object.

    Raises:
        HarnessError: When the file is missing, is not JSON, or is not an object.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"{path}: {exc}"
        raise HarnessError(msg) from exc
    if not isinstance(data, dict):
        msg = f"{path}: top level is not an object"
        raise HarnessError(msg)
    return data


def part_name(number: int) -> str:
    """Return the file name of part `number`.

    Returns:
        The name, for example `files-3.json`.
    """
    return f"files-{number}.json"


def part_paths(folder: Path) -> list[Path]:
    """Return the part files of `folder`, sorted by their number.

    Returns:
        The paths, so that `files-10.json` comes after `files-9.json`.

    Raises:
        HarnessError: When no part exists or a name does not read `files-<number>.json`.
    """
    found: list[tuple[int, Path]] = []
    for path in folder.glob(PART_GLOB):
        match = PART_NAME.fullmatch(path.name)
        if match is None:
            msg = f"{path}: a part file must be named files-<number>.json"
            raise HarnessError(msg)
        found.append((int(match.group(1)), path))
    if not found:
        msg = f"{folder}: no part file files-<number>.json"
        raise HarnessError(msg)
    return [path for _, path in sorted(found)]


def load_parts(folder: Path) -> Doc:
    """Read the parts of `folder` in number order and merge them.

    Returns:
        One document with the merged `base_files` and `pr_files`.

    Raises:
        HarnessError: When a part is bad, holds another field, or repeats a path of its section.
    """
    merged: Doc = {}
    for path in part_paths(folder):
        for field, section in read_object(path).items():
            if field not in TREE_FIELDS:
                msg = f"{path}: {field!r} is not a file section"
                raise HarnessError(msg)
            if not isinstance(section, dict):
                msg = f"{path}: {field} is not an object"
                raise HarnessError(msg)
            target = merged.setdefault(field, {})
            clash = sorted(target.keys() & section.keys())
            if clash:
                msg = f"{path}: {field} paths {clash} are in two parts"
                raise HarnessError(msg)
            target.update(section)
    return merged


def render(part: Doc) -> str:
    """Return the text of one part file.

    Returns:
        The JSON text, with indent 1 and a final newline.
    """
    return json.dumps(part, indent=1) + "\n"


def _blank() -> Doc:
    return {field: {} for field in TREE_FIELDS}


def _entries(trees: Doc) -> Iterator[tuple[str, str, Json]]:
    for field in TREE_FIELDS:
        if field in trees:
            for path, body in trees[field].items():
                yield field, path, body


def split_trees(trees: Doc) -> list[Doc]:
    """Group the paths of `trees` into parts, in order.

    A part takes paths until it would pass `PART_TARGET_LINES` lines. One path may fill a
    part alone up to `PART_MAX_LINES` lines.

    Returns:
        The parts. An empty `trees` gives one part with two empty sections.

    Raises:
        HarnessError: When one path alone needs more than `PART_MAX_LINES` lines.
    """
    parts: list[Doc] = []
    current = _blank()
    count = 0
    for field, path, body in _entries(trees):
        current[field].update({path: body})
        count += 1
        if len(render(current).splitlines()) <= PART_TARGET_LINES:
            continue
        if count > 1:
            del current[field][path]
            parts.append(current)
            current = _blank()
            current[field][path] = body
        count = 1
        size = len(render(current).splitlines())
        if size > PART_MAX_LINES:
            msg = f"{field}: {path} needs {size} lines, a part holds {PART_MAX_LINES}"
            raise HarnessError(msg)
    parts.append(current)
    return parts


def write_parts(trees: Doc, folder: Path) -> None:
    """Write the parts of `trees` into `folder`.

    A `files-<number>.json` file of an earlier write that no part replaces is removed.
    """
    parts = split_trees(trees)
    keep = {part_name(number) for number in range(1, len(parts) + 1)}
    for old in folder.glob(PART_GLOB):
        if old.name not in keep:
            old.unlink()
    for number, part in enumerate(parts, 1):
        (folder / part_name(number)).write_text(render(part), encoding="utf-8", newline="\n")


def part_problems(folder: Path) -> list[str]:
    """Return the problems of the part files of one fixture folder.

    Returns:
        One text per problem. An empty list means every part is within `PART_MAX_LINES`.
    """
    try:
        paths = part_paths(folder)
    except HarnessError as exc:
        return [str(exc)]
    sizes = {path.name: len(path.read_text(encoding="utf-8").splitlines()) for path in paths}
    return [
        f"{name}: {size} lines, a part holds {PART_MAX_LINES}"
        for name, size in sizes.items()
        if size > PART_MAX_LINES
    ]
