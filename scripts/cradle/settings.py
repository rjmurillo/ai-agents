"""The settings of Claude Code that an experiment may change in a worker copy.

They decide when a session compacts. Any other name is refused, because a setting is
an environment value, and one could hand the worker a credential or another gateway.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING

from scripts.cradle.sandbox import CradleError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

BASELINE = "baseline"
NO_COMPACTION = "DISABLE_AUTO_COMPACT"
WINDOW = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
PERCENT = "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"
#: The lowest and the highest value of each setting. Claude Code takes no window under
#: 100,000 tokens, and no model has a context over 1,000,000.
RANGES: Mapping[str, tuple[int, int]] = MappingProxyType(
    {
        WINDOW: (100_000, 1_000_000),
        PERCENT: (1, 100),
        NO_COMPACTION: (1, 1),
    }
)
EXAMPLE = f"{WINDOW}=120000"


def parse_settings(texts: Sequence[str]) -> dict[str, str]:
    """Split each ``NAME=VALUE``.

    Returns:
        The values by name, not yet checked.

    Raises:
        CradleError: A text has no ``=``, or two texts have one name.
    """
    settings: dict[str, str] = {}
    for text in texts:
        name, equals, value = text.partition("=")
        if not equals:
            message = f"the setting {text!r} has no '='. Example: {EXAMPLE}"
            raise CradleError(message)
        if name in settings:
            message = f"the setting {name} is given twice"
            raise CradleError(message)
        settings[name] = value
    return settings


def _check_value(name: str, value: str) -> None:
    if name not in RANGES:
        message = f"{name!r} is no setting of a run. Use {', '.join(RANGES)}. Example: {EXAMPLE}"
        raise CradleError(message)
    low, high = RANGES[name]
    # The length comes first: Python refuses to read a number of over 4,300 digits.
    plain = value.isascii() and value.isdigit() and len(value) <= len(str(high))
    if not plain or value.startswith("0") or not low <= int(value) <= high:
        allowed = str(low) if low == high else f"a whole number from {low} to {high}"
        message = f"{name}={value!r} is not allowed. The value is {allowed}"
        raise CradleError(message)


def check_settings(settings: Mapping[str, str], arm: str) -> None:
    """Refuse a setting that does nothing or does more than change the compaction.

    Raises:
        CradleError: A name or a value is not allowed, two settings contradict each
            other, or the arm name says that nothing changed.
    """
    for name, value in settings.items():
        _check_value(name, value)
    if NO_COMPACTION in settings and len(settings) > 1:
        message = f"{NO_COMPACTION} leaves the other settings without effect"
        raise CradleError(message)
    # On its own it also makes the default window larger, so the arm would change two things.
    if PERCENT in settings and WINDOW not in settings:
        message = f"{PERCENT} needs {WINDOW} beside it"
        raise CradleError(message)
    if settings and arm == BASELINE:
        message = f"a run with a setting is not the {BASELINE}. Give it a name with --arm"
        raise CradleError(message)
