"""Scan identical plugin copies once, and report the result on every path.

One plugin source file ships in up to ten trees under ``src/``. Semgrep reads one
file at a time, so equal bytes give equal findings, unless a rule's ``paths:``
filter selects by path. So two files share a scan only when their bytes and their
paths below the plugin root are both equal. A rule that names a plugin tree itself
would break this; the scan uses only registry rules, which cannot know these trees.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, Protocol, TypedDict, TypeVar

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from pathlib import Path

    from scripts.validation.semgrep_findings import JsonValue

# A closed list, not `src/<any folder>/`. A push could otherwise pick a folder that
# a rule filters on, such as `src/hermes/.github/`, and share a scan that skips the
# rule. A tree missing from this list is scanned in full.
PLUGIN_ROOT_RE = re.compile(
    r"\Asrc/(?:claude|codex|copilot-cli|cursor|muse|"
    r"hermes/project-toolkit-(?:authoring|azure-devops|delivery|knowledge|quality))/"
)


class FinishedScan(Protocol):
    """The parts of a finished Semgrep process that this module reads and rewrites."""

    returncode: int
    stdout: str
    stderr: str


ScanT = TypeVar("ScanT", bound=FinishedScan)


class _Record(TypedDict, total=False):
    """One finding or error. Other keys are copied as they are."""

    path: str
    extra: dict[str, JsonValue]


def group_copies(tree: Path, paths: Sequence[str]) -> dict[str, list[str]]:
    """Group scan targets that Semgrep must report the same way.

    Returns:
        Each target to scan, mapped to every target it stands for, itself first.
        Targets are absolute paths in ``tree``, in the order of ``paths``.
    """
    groups: dict[str, list[str]] = {}
    scanned: dict[tuple[str, str], str] = {}
    for path in paths:
        target = str(tree / path)
        key = _copy_key(tree, path)
        first = scanned.setdefault(key, target) if key else target
        groups.setdefault(first, []).append(target)
    return groups


def drop_copies(
    batches: Iterable[Sequence[str]], groups: Mapping[str, Sequence[str]]
) -> list[list[str]]:
    """Keep only the targets to scan in each batch.

    Returns:
        The batches in order, without those that held only copies.
    """
    kept = ([target for target in batch if target in groups] for batch in batches)
    return [batch for batch in kept if batch]


def _copy_key(tree: Path, path: str) -> tuple[str, str] | None:
    # Copies share this key. None means: scan the file on its own.
    shared_path, in_plugin = PLUGIN_ROOT_RE.subn("", path)
    if not in_plugin:
        return None
    try:
        content = (tree / path).read_bytes()
    except OSError:
        return None  # Semgrep then reports the unreadable target itself.
    return shared_path, hashlib.sha256(content).hexdigest()


def expand_result(result: ScanT, groups: Mapping[str, Sequence[str]]) -> ScanT:
    """Expand one batch's report to every copy, and explain Semgrep's lower counts.

    Returns:
        The same ``result``, changed in place.
    """
    expanded = expand_report(result.stdout, groups)
    if expanded != result.stdout:
        result.stdout = expanded
        paths = sum(len(group) for group in groups.values())
        result.stderr += (
            f"NOTE: Semgrep read {len(groups)} file(s) for {paths} paths. Its counts "
            "above skip identical copies; the JSON report lists every path.\n"
        )
    return result


def expand_report(stdout: str, groups: Mapping[str, Sequence[str]]) -> str:
    """Add the records of each scanned target again for every copy it stands for.

    Returns:
        The expanded report, or ``stdout`` unchanged if any part has the wrong shape.
        The caller checks the scanned paths against every copy, so a copy that is not
        listed there blocks the push.
    """
    copies = {target: group[1:] for target, group in groups.items() if len(group) > 1}
    if not copies:
        return stdout
    try:
        report = json.loads(stdout)
        records = {name: report[name] for name in ("results", "errors") if name in report}
        if not _all_lists(report["paths"]["scanned"], *records.values()):
            return stdout
        report |= {
            name: [found for record in part for found in _expand(record, copies)]
            for name, part in records.items()
        }
        report["paths"]["scanned"] = [
            path for target in report["paths"]["scanned"] for path in _with_copies(target, copies)
        ]
    except (AttributeError, KeyError, TypeError, ValueError):
        return stdout
    return json.dumps(report)


def join_results(results: Sequence[ScanT]) -> ScanT:
    """Join the checked results of all batches: every record, and exit 1 if any blocks.

    Each report passed the caller's target check, so it is a JSON object with error and
    scanned lists. That check does not cover ``results``: a report without that list
    adds none. Any other key comes from the first report.

    Returns:
        The first result, changed in place. A single result keeps its exact report.
    """
    joined = results[0]
    if len(results) > 1:
        reports = [json.loads(result.stdout) for result in results]
        findings = [report.get("results") for report in reports]
        report = reports[0] | {
            "results": [found for batch in findings if isinstance(batch, list) for found in batch],
            "errors": [error for report in reports for error in report["errors"]],
            "paths": reports[0]["paths"]
            | {"scanned": [path for report in reports for path in report["paths"]["scanned"]]},
        }
        joined.stdout = json.dumps(report)
        joined.stderr = "".join(result.stderr for result in results)
        joined.returncode = max(result.returncode for result in results)
    return joined


def add_finished(failed: ScanT, finished: Sequence[ScanT]) -> ScanT:
    """Put the joined report of the finished batches before the output of a failed one.

    The failed output may be no valid JSON, so the two texts stay separate.

    Returns:
        The ``failed`` result, changed in place. It keeps its exit code.
    """
    if finished:
        before = join_results(finished)
        failed.stdout = f"{before.stdout}\n{failed.stdout}"
        failed.stderr = f"{before.stderr}{failed.stderr}"
    return failed


def _all_lists(*parts: JsonValue) -> bool:
    return all(isinstance(part, list) for part in parts)


def _with_copies(target: str, copies: Mapping[str, Sequence[str]]) -> list[str]:
    return [target, *copies.get(target, ())]


def _expand(record: _Record, copies: Mapping[str, Sequence[str]]) -> list[_Record]:
    target = record.get("path", "")
    return [record, *(_move(record, target, copy) for copy in copies.get(target, ()))]


def _move(record: _Record, old: str, new: str) -> _Record:
    # Replace the absolute path in the JSON text, so nested spans and messages move too.
    text = json.dumps(record).replace(json.dumps(old)[1:-1], json.dumps(new)[1:-1])
    moved: _Record = json.loads(text)
    # Semgrep hashes the absolute path into the fingerprint. The scan tree is a
    # random temporary folder, so no true value exists to write for a copy.
    if "extra" in moved:
        moved["extra"].pop("fingerprint", None)
    return moved
