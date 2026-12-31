"""The shape of a change record, and the checks that a record must pass.

Each check stops at the first fault with a message that names the field.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, NoReturn, TypedDict

from change_text import Phrase, RecordError, has_link

if TYPE_CHECKING:
    from typing import TypeAlias

    Json: TypeAlias = "dict[str, Json] | list[Json] | str | int | float | bool | None"

SCHEMA = "instruction-change/1"
# Each type names the evidence kinds that can settle it.
TYPES: dict[str, frozenset[str]] = {
    "ruling-reversal": frozenset({"ruling"}),
    "superseded-route": frozenset({"ruling", "audit"}),
    "escalation-path": frozenset({"ruling", "failure"}),
    "failure-rule": frozenset({"failure"}),
    "gate-threshold": frozenset({"measurement"}),
    "schema-drift": frozenset({"audit", "failure"}),
}
KINDS = frozenset({"ruling", "failure", "measurement", "audit"})
# These types replace text that exists, so the record must name the old text.
NEEDS_RETIRED = frozenset({"ruling-reversal", "superseded-route"})
KEYS = frozenset(
    {
        "schema",
        "type",
        "rule",
        "evidence",
        "carriers",
        "retired",
        "history",
        "exclude",
        "live_carriers",
        "verification",
    }
)
_DATE = re.compile(r"(?<!\d)[0-9]{4}-[0-9]{2}-[0-9]{2}(?!\d)")


class Carrier(TypedDict):
    """A file that states the rule, and the new text in it."""

    path: str
    must_contain: str


class DatedFile(TypedDict):
    """A file that keeps old text in blocks that hold the marker."""

    path: str
    marker: str


class LiveCarrier(TypedDict):
    """A copy outside the repository. The read-back is what someone saw there."""

    name: str
    readback: Json


class Record(TypedDict):
    """The parts of a valid record that the check reads."""

    type: str
    carriers: list[Carrier]
    retired: list[str]
    history: list[DatedFile]
    exclude: list[str]
    live_carriers: list[LiveCarrier]
    verification: dict[str, Json]


def _refuse(message: str) -> NoReturn:
    raise RecordError(message)


def under(path: str, prefixes: list[str]) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in prefixes)


def _printable(char: str) -> bool:
    # Not a control character, and not half of a surrogate pair.
    return unicodedata.category(char) not in {"Cc", "Cs"}


def _is_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _text(value: Json, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        _refuse(f"{where} must be a nonblank string")
    if any(char not in "\n\t" and not _printable(char) for char in value):
        _refuse(f"{where} must not hold control characters: {value!r}")
    return value


def _items(value: Json, where: str) -> list[Json]:
    if not isinstance(value, list):
        _refuse(f"{where} must be a list")
    return value


def _fields(value: Json, where: str, names: tuple[str, ...]) -> dict[str, Json]:
    if not isinstance(value, dict) or set(value) != set(names):
        _refuse(f"{where} must hold exactly: {', '.join(names)}")
    return value


def _iso_date(value: Json, where: str) -> None:
    text = _text(value, where)
    if not _DATE.fullmatch(text) or not _is_date(text):
        _refuse(f"{where} must be a YYYY-MM-DD date")


def _rel(value: Json, where: str) -> str:
    # A repository-relative POSIX path that stays inside the repository.
    text = _text(value, where)
    path = PurePosixPath(text)
    outside = path.is_absolute() or ".." in path.parts or not path.parts
    if outside or any(char in text for char in "\\\n\t"):
        _refuse(f"{where} must be a relative path inside the repository: {text!r}")
    return path.as_posix()


def _check_evidence(value: Json, change_type: str) -> None:
    kinds = set()
    for index, entry in enumerate(_items(value, "evidence")):
        where = f"evidence[{index}]"
        fields = _fields(entry, where, ("kind", "ref", "date", "result"))
        kind = _text(fields["kind"], f"{where}.kind")
        if kind not in KINDS:
            _refuse(f"{where}.kind must be one of: {', '.join(sorted(KINDS))}")
        _text(fields["ref"], f"{where}.ref")
        _text(fields["result"], f"{where}.result")
        _iso_date(fields["date"], f"{where}.date")
        kinds.add(kind)
    allowed = TYPES[change_type]
    if not kinds & allowed:
        _refuse(f"{change_type} needs evidence of kind: {', '.join(sorted(allowed))}")


def _carriers(value: Json) -> list[Carrier]:
    carriers: list[Carrier] = []
    for index, entry in enumerate(_items(value, "carriers")):
        where = f"carriers[{index}]"
        fields = _fields(entry, where, ("path", "must_contain"))
        path = _rel(fields["path"], f"{where}.path")
        wording = _text(fields["must_contain"], f"{where}.must_contain")
        Phrase(wording, f"{where}.must_contain")
        carriers.append({"path": path, "must_contain": wording})
    if not carriers:
        _refuse("carriers must name at least one file")
    return carriers


def _retired(value: Json, change_type: str) -> list[str]:
    retired = []
    for index, entry in enumerate(_items(value, "retired")):
        where = f"retired[{index}]"
        phrase = _text(entry, where)
        Phrase(phrase, where)
        if has_link(phrase):
            # A copy can hold the same words with no link, or with another path.
            _refuse(f"{where} must hold the words or the link target, not a link: {phrase!r}")
        retired.append(phrase)
    if change_type in NEEDS_RETIRED and not retired:
        _refuse(f"{change_type} must name at least one retired phrase")
    return retired


def _history(value: Json) -> list[DatedFile]:
    history: list[DatedFile] = []
    for index, entry in enumerate(_items(value, "history")):
        where = f"history[{index}]"
        fields = _fields(entry, where, ("path", "marker"))
        path = _rel(fields["path"], f"{where}.path")
        marker = _text(fields["marker"], f"{where}.marker")
        if not any(_is_date(text) for text in _DATE.findall(marker)):
            _refuse(f"{where}.marker must hold a real YYYY-MM-DD date")
        history.append({"path": path, "marker": marker})
    return history


def _exclude(value: Json, carriers: list[Carrier]) -> list[str]:
    prefixes = enumerate(_items(value, "exclude"))
    exclude = [_rel(prefix, f"exclude[{index}]") for index, prefix in prefixes]
    for entry in carriers:
        if under(entry["path"], exclude):
            _refuse(f"exclude covers the carrier {entry['path']}")
    return exclude


def _live_carriers(value: Json) -> list[LiveCarrier]:
    live: list[LiveCarrier] = []
    for index, entry in enumerate(_items(value, "live_carriers")):
        fields = _fields(entry, f"live_carriers[{index}]", ("name", "readback"))
        name = _text(fields["name"], f"live_carriers[{index}].name")
        live.append({"name": name, "readback": fields["readback"]})
    return live


def once(pairs: list[tuple[str, Json]]) -> dict[str, Json]:
    """Refuse a repeated key. JSON keeps the last one and drops the rest in silence.

    Returns:
        The object that the pairs make.
    """
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        _refuse(f"a key stands twice in one object: {', '.join(names)}")
    return dict(pairs)


def validate(raw: Json) -> Record:
    """Check the record and clean its paths.

    Returns:
        The parts that the check reads.
    """
    if not isinstance(raw, dict) or set(raw) != KEYS:
        _refuse(f"the record must hold exactly: {', '.join(sorted(KEYS))}")
    if raw["schema"] != SCHEMA:
        _refuse(f"schema must be {SCHEMA}")
    change_type = raw["type"]
    if not isinstance(change_type, str) or change_type not in TYPES:
        _refuse(f"type must be one of: {', '.join(TYPES)}")
    _text(raw["rule"], "rule")
    _check_evidence(raw["evidence"], change_type)
    carriers = _carriers(raw["carriers"])
    return {
        "type": change_type,
        "carriers": carriers,
        "retired": _retired(raw["retired"], change_type),
        "history": _history(raw["history"]),
        "exclude": _exclude(raw["exclude"], carriers),
        "live_carriers": _live_carriers(raw["live_carriers"]),
        "verification": _fields(
            raw["verification"], "verification", ("command", "before", "after")
        ),
    }
