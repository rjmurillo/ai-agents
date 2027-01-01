"""The field names of the real GitHub and the real ``gh``, read from them on 2027-01-01.

A session can ask for a field that does not exist. The real service refuses that field, and the
fake refuses it in the same words. A real field that the fake does not hold is a gap of the fake.
``fields.json`` holds the types that a pull request leads to. The fake does not check other types.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.fake_github.store import NOT_SERVED, ServiceError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_proof.fake_github.store import Item

_REAL = json.loads(Path(__file__).with_name("fields.json").read_text(encoding="utf-8"))


class Kind(NamedTuple):
    """The fields of one GraphQL type. ``links`` name the type behind a field."""

    links: dict[str, str]
    plain: list[str]


TYPES: dict[str, Kind] = {
    name: Kind(kind["links"], kind["plain"].split()) for name, kind in _REAL["graphql"].items()
}
#: The fields that each command takes for ``--json``.
COMMANDS: dict[str, list[str]] = {name: text.split() for name, text in _REAL["gh"].items()}


def pick(node: Item, names: Sequence[str], command: str) -> Item:
    """Take the fields that ``gh <command> --json`` names.

    Returns:
        Those fields.

    Raises:
        ServiceError: ``gh`` has no such field, or this fake does not hold it.
    """
    for name in names:
        if name not in COMMANDS.get(command, names):
            raise ServiceError(422, f'Unknown JSON field: "{name}"')
    for name in names:
        if name not in node:
            raise ServiceError(501, f"JSON field {name!r} {NOT_SERVED}")
    return {name: node[name] for name in names}
