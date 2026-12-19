"""Type names and small base classes that the harness modules share."""

from __future__ import annotations

import copy
from typing import Any, ClassVar

# A decoded JSON value. Its shape depends on the file or the event it came from.
Json = Any
# A decoded JSON object.
Doc = dict[str, Json]


def json_count(value: Json) -> int | None:
    """Return `value` when it is a JSON integer, else None.

    A JSON `true` or `false` decodes to a Python bool, and a bool is an int in Python, so a bare
    `isinstance(value, int)` accepts it. A count is a number, never a flag.

    Returns:
        The integer, or None for a bool, a float, text, null, or any other type.
    """
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class HarnessError(RuntimeError):
    """A setup, fixture, or arm step of the harness failed."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class Record:
    """A mutable record with named fields, each with a default.

    A subclass sets `DEFAULTS` (field name to default value) and declares the
    field types as class-level annotations. Each instance gets its own copy of
    every default, so a list or dict is never shared.
    """

    DEFAULTS: ClassVar[Doc] = {}

    def __init__(self, **fields: Json) -> None:
        unknown = sorted(set(fields) - set(self.DEFAULTS))
        if unknown:
            msg = f"{type(self).__name__} has no field {unknown}"
            raise TypeError(msg)
        for name, default in self.DEFAULTS.items():
            setattr(self, name, fields[name] if name in fields else copy.deepcopy(default))

    def to_dict(self) -> Doc:
        """Return a deep copy of the fields, in declaration order.

        Returns:
            Field name to value.
        """
        return {name: copy.deepcopy(getattr(self, name)) for name in self.DEFAULTS}

    def __eq__(self, other: Json) -> bool:
        return isinstance(other, type(self)) and self.to_dict() == other.to_dict()

    def __hash__(self) -> int:
        """Refuse to hash: the fields are mutable.

        Raises:
            TypeError: Always.
        """
        msg = f"unhashable type: {type(self).__name__!r}"
        raise TypeError(msg)

    def __repr__(self) -> str:
        shown = ", ".join(f"{name}={getattr(self, name)!r}" for name in self.DEFAULTS)
        return f"{type(self).__name__}({shown})"
