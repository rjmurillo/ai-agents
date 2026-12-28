"""Read and check Cradle run records (issue #8534).

A record says what one run did. It does not say whether the answer was right:
a grader decides that, so ``completed`` with a wrong diff is a normal record.
"""

from __future__ import annotations

import base64
import json
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeAlias

from jsonschema import Draft202012Validator

from scripts.eval.actionability_io import atomic_write_text

if TYPE_CHECKING:
    from collections.abc import Iterator

    from scripts.friction_judge.schema import JsonValue

Record: TypeAlias = dict[str, Any]

REPO_ROOT = Path(__file__).resolve().parents[2]
STORE = REPO_ROOT / ".project-toolkit/factory/cradle"
SCHEMA_PATH = STORE / "run-record.schema.json"
SCHEMA_VERSION = 1
#: An action explains its own null through this field, so ``unmeasured`` stays short.
NO_EXIT_CODE = frozenset({"not_applicable", "unknown"})
#: Objects with a value that can be null.
OBJECTS = ("subject", "inputs", "result", "usage")
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
HTTP_OK = 200
#: Rows where a null is explained in the row or by the run's own reason for all rows.
ROW_LISTS = ("requests", "compactions")


class RecordError(ValueError):
    """The file is not a record, or the record breaks the format."""

    def __init__(self, path: Path, found: list[str]) -> None:
        super().__init__(f"{path}: {'; '.join(found)}")
        self.found = found


@cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


def _null_paths(record: Record) -> Iterator[str]:
    """Yield the path of each null that ``unmeasured`` must explain.

    Rows of a list share one path, such as ``requests[].output_tokens``.

    Yields:
        The path of one null.
    """
    for key, value in record.items():
        if value is None:
            yield key
        elif key in OBJECTS:
            yield from (f"{key}.{name}" for name, held in value.items() if held is None)
        elif key in ROW_LISTS:
            yield from (
                f"{key}[].{name}" for row in value for name, held in row.items() if held is None
            )


def _action_problems(actions: list[Record]) -> Iterator[str]:
    ids = [action["id"] for action in actions]
    if len(ids) != len(set(ids)):
        yield "two actions share one id"
    if "main" in ids:
        yield "an action has the id main, which names the main thread"
    actors = {"main"}
    for position, action in enumerate(actions):
        label = f"actions[{position}]"
        if action["index"] != position:
            yield f"{label}.index is {action['index']}, expected {position}"
        if (action["exit_code"] is None) != (action["exit_code_source"] in NO_EXIT_CODE):
            yield f"{label}: exit_code and exit_code_source disagree"
        if action["exit_code_source"] == "inferred" and action["exit_code"] != 0:
            yield f"{label}: only the exit code 0 can be inferred"
        if action["exit_code_source"] == "inferred" and action["is_error"]:
            yield f"{label}: a failed action has no inferred exit code"
        shown = {action["denied"], action["denied_by"] != "none", bool(action["denied_evidence"])}
        if len(shown) > 1:
            yield f"{label}: denied, denied_by, and denied_evidence disagree"
        if action["actor"] not in actors:
            yield f"{label}: no earlier action started the actor {action['actor']}"
        actors.add(action["id"])


def _time_problems(record: Record) -> Iterator[str]:
    times = []
    for name in ("started_at", "ended_at"):
        try:
            times.append(datetime.fromisoformat(record[name]))
        except ValueError as exc:
            yield f"{name} is not a real time: {exc}"
    if times != sorted(times):
        yield "ended_at is before started_at"


def _diff_problems(result: Record) -> Iterator[str]:
    diff, encoding = result["diff"], result["diff_encoding"]
    try:
        if diff is not None and encoding == "base64":
            base64.b64decode(diff, validate=True)
        elif diff is not None:
            diff.encode("utf-8")
    except ValueError as exc:
        yield f"result.diff is not {encoding}: {exc}"


def _usage_problems(record: Record) -> Iterator[str]:
    answered = [row for row in record["requests"] if row["http_status"] == HTTP_OK]
    for name in TOKEN_FIELDS:
        counts = [row[name] for row in answered]
        total = record["usage"][name]
        if total is not None and None in counts:
            yield f"usage.{name} is {total}, and an answered request has no count"
        elif total is not None and total != sum(counts):
            yield f"usage.{name} is {total}, and the answered requests add up to {sum(counts)}"


def _number_problems(record: Record) -> Iterator[str]:
    """Find a number that JSON lacks. The schema takes NaN, and 1e400 loads as Infinity.

    Yields:
        The error of the JSON writer.
    """
    try:
        json.dumps(record, allow_nan=False)
    except (ValueError, RecursionError) as exc:
        yield f"the record has no form in JSON: {exc}"


def problems(record: JsonValue) -> list[str]:
    """Check a record against the schema and the rules that a schema cannot state.

    Returns:
        What breaks the format. An empty list means that the record is valid.
    """
    found = [
        f"{'.'.join(str(part) for part in error.absolute_path) or 'record'}: {error.message[:200]}"
        for error in _validator().iter_errors(record)
    ]
    if found or not isinstance(record, dict):
        return sorted(found)
    checked: Record = record
    nulls = set(_null_paths(checked))
    reasons = set(checked["unmeasured"])
    found += [f"{path} is null and unmeasured gives no reason" for path in sorted(nulls - reasons)]
    found += [f"unmeasured names {path}, which is not null" for path in sorted(reasons - nulls)]
    found += _action_problems(checked["actions"])
    found += _diff_problems(checked["result"])
    found += _time_problems(checked)
    found += _usage_problems(checked)
    found += _number_problems(checked)
    return found


def _no_constant(name: str) -> None:
    """
    Raises:
        ValueError: Always. JSON has no NaN and no Infinity.
    """
    message = f"{name} is not a JSON number"
    raise ValueError(message)


def load(path: Path) -> Record:
    """Read a record and check it. A file that does not open is an ``OSError``.

    Returns:
        The record.

    Raises:
        RecordError: The file is not JSON, or breaks the format.
    """
    raw = path.read_bytes()
    try:
        record = json.loads(raw.decode("utf-8"), parse_constant=_no_constant)
    except (ValueError, RecursionError) as exc:
        raise RecordError(path, [f"cannot read: {exc}"]) from exc
    found = problems(record)
    if found:
        raise RecordError(path, found)
    return dict(record)


def _layout(record: Record) -> str:
    """Put each field, and each row of a list, on one line. A run has many rows.

    Returns:
        The record as JSON. A number with no form in JSON gives a ValueError.
    """

    def write(value: JsonValue) -> str:
        return json.dumps(value, ensure_ascii=False, allow_nan=False)

    fields = []
    for name, value in record.items():
        text = write(value)
        if isinstance(value, list) and value:
            rows = ",\n".join(f"    {write(row)}" for row in value)
            text = f"[\n{rows}\n  ]"
        fields.append(f"  {write(name)}: {text}")
    return "{\n" + ",\n".join(fields) + "\n}\n"


def _readable(record: Record) -> Record:
    """Put a question mark for each half of an emoji in the text that a run shows.

    Returns:
        The record, with an output and a final message that UTF-8 can hold.
    """

    def whole(text: str) -> str:
        return text.encode("utf-8", "replace").decode("utf-8")

    said = record["final_message"]
    return record | {
        "final_message": said and whole(said),
        "actions": [row | {"output": whole(row["output"])} for row in record["actions"]],
    }


def dump(record: Record, path: Path) -> None:
    """Check a record and write it. An invalid record is never written.

    The file appears in one step. A write that stops halfway leaves an older record whole.

    A tool can cut its output inside an emoji. The half that is left has no UTF-8
    form. It becomes a question mark in an output or in the final message, and a
    JSON escape in each other place, so two ids stay different. JSON joins two such
    halves into one character, so a record that JSON does not give back is refused.

    Raises:
        RecordError: The record breaks the format.
    """
    found = problems(record)
    if found:
        raise RecordError(path, found)
    shown = _readable(record)
    try:
        raw = _layout(shown).encode("utf-8", "backslashreplace")
    except ValueError as exc:
        raise RecordError(path, [str(exc)]) from exc
    if json.loads(raw) != shown:
        raise RecordError(path, ["JSON does not give the same record back"])
    atomic_write_text(path, raw.decode("utf-8"))
