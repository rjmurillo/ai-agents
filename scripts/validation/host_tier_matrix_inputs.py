"""Inputs of the host tier matrix gate: the smoke workflow, the preset, and the doc tables.

Loads ``.github/workflows/plugin-cli-smoke.yml``, the ``plugin-cli-smoke``
preset, and the tier table of a Markdown doc. The checks on those inputs live in
``host_tier_matrix_legs.py`` and ``check_host_tier_matrix.py``.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import NamedTuple, TypeAlias

import yaml

# Untyped YAML data as ``yaml.safe_load`` returns it.
YamlValue: TypeAlias = "str | int | float | bool | list[YamlValue] | dict[str, YamlValue] | None"

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

WORKFLOW = ".github/workflows/plugin-cli-smoke.yml"
PRESET_NAME = "plugin-cli-smoke"

_CHECK_FLAGS = ("--skippable-check", "--check")
_HEADER = ("Host", "Tier", "CI job")

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_DELIMITER_CELL = re.compile(r"^:?-+:?$")
_BACKTICK_SPAN = re.compile(r"`([^`]+)`")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


class TierMatrixConfigError(Exception):
    """An input is missing or not the expected shape, so the gate cannot run."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def read_text(repo_root: Path, rel: str) -> str:
    path = repo_root / rel
    if not path.is_file():
        msg = f"file not found: {rel}"
        raise TierMatrixConfigError(msg)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        msg = f"cannot read {rel}: {exc}"
        raise TierMatrixConfigError(msg) from exc


def load_workflow(repo_root: Path) -> tuple[dict[str, YamlValue], dict[str, YamlValue]]:
    """Load the smoke workflow.

    Returns:
        The workflow mapping and its ``jobs`` mapping with string keys.

    Raises:
        TierMatrixConfigError: The file is missing, is not YAML, or has no ``jobs`` mapping.
    """
    text = read_text(repo_root, WORKFLOW)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        msg = f"{WORKFLOW} is not valid YAML: {exc}"
        raise TierMatrixConfigError(msg) from exc
    match data:
        case {"jobs": dict() as jobs}:
            return data, {str(key): value for key, value in jobs.items()}
        case _:
            msg = f"{WORKFLOW} is not a YAML mapping with a 'jobs' mapping"
            raise TierMatrixConfigError(msg)


def preset_checks() -> dict[str, str]:
    """Map each check env name in the preset to its expected value.

    ``smoke_result`` loads here, not at module load, so a missing or broken file
    is a config error (exit 2) and not a traceback.

    Returns:
        Check env name to expected result for ``PRESETS[PRESET_NAME]``.

    Raises:
        TierMatrixConfigError: ``smoke_result`` cannot load or lacks the preset.
    """
    try:
        presets = importlib.import_module("smoke_result").PRESETS
    except Exception as exc:
        msg = f"cannot import PRESETS from scripts/validation/smoke_result.py: {exc!r}"
        raise TierMatrixConfigError(msg) from exc
    if PRESET_NAME not in presets:
        msg = f"preset {PRESET_NAME!r} not found in scripts/validation/smoke_result.py"
        raise TierMatrixConfigError(msg)
    preset = presets[PRESET_NAME]
    return {
        preset[index + 1]: preset[index + 2]
        for index, item in enumerate(preset[:-2])
        if item in _CHECK_FLAGS
    }


class Row(NamedTuple):
    host: str
    tier: str
    jobs: tuple[str, ...]


class DocTable(NamedTuple):
    """Tier tables found in one doc, and the rows of the single usable one."""

    table_count: int
    rows: list[Row]


def _split_cells(line: str) -> list[str]:
    body = line.strip()
    body = body.removeprefix("|").removesuffix("|")
    return [cell.strip() for cell in _UNESCAPED_PIPE.split(body)]


def _is_delimiter(line: str) -> bool:
    cells = _split_cells(line)
    return (
        line.strip().startswith("|")
        and bool(cells)
        and all(_DELIMITER_CELL.match(cell) for cell in cells)
    )


def _is_tier_header(line: str) -> bool:
    return line.strip().startswith("|") and tuple(_split_cells(line)[:3]) == _HEADER


def _unfenced_lines(text: str) -> list[str]:
    """Drop fenced code blocks.

    Returns:
        The lines of ``text`` that sit outside fenced code blocks.
    """
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        match = _FENCE.match(line)
        if match and fence is None:
            fence = match.group(1)[0]
        elif match and fence == match.group(1)[0]:
            fence = None
        elif fence is None:
            kept.append(line)
    return kept


def _to_row(line: str) -> Row:
    cells = _split_cells(line)
    cells += [""] * (3 - len(cells))
    jobs = tuple(span.strip() for span in _BACKTICK_SPAN.findall(cells[2]))
    return Row(host=cells[0], tier=cells[1], jobs=jobs)


def _opens_table(header: str, delimiter: str) -> bool:
    """Check that a header and delimiter row open a table GitHub renders.

    GitHub renders no table when the two rows differ in cell count.

    Returns:
        True when the header is the tier header and both rows have equal cell counts.
    """
    return (
        _is_tier_header(header)
        and _is_delimiter(delimiter)
        and len(_split_cells(header)) == len(_split_cells(delimiter))
    )


def parse_tier_tables(text: str) -> DocTable:
    """Find the tier tables in Markdown ``text`` and parse the first one's rows.

    Returns:
        The table count and the rows of the first table.
    """
    lines = _unfenced_lines(text)
    table_count = 0
    rows: list[Row] = []
    index = 0
    while index < len(lines):
        is_table = index + 1 < len(lines) and _opens_table(lines[index], lines[index + 1])
        if not is_table:
            index += 1
            continue
        table_count += 1
        index += 2
        while index < len(lines) and lines[index].strip().startswith("|"):
            if table_count == 1:
                rows.append(_to_row(lines[index]))
            index += 1
    return DocTable(table_count, rows)
