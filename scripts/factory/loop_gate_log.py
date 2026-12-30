"""Read from a ``pre_pr.py`` log whether only the count ratchets' time limit stopped it.

The summary line of ``Count Ratchets`` reads the same for a time limit and for a count
over its ceiling, and a check that reads ``BLOCKED`` can stop the gate or not. This reads
the two places that tell them apart: the list of the checks that blocked, and the
section of ``Count Ratchets``. A run with ``--compact`` prints that section in another
order, so its answer is always no.
"""

from __future__ import annotations

import re

_BLOCKING_LIST = re.compile(
    r"^RESULT: (?P<count>\d+) validation\(s\) blocked the gate\n"
    r"(?P<rows>.*?)^Fix suggestions:$",
    re.MULTILINE | re.DOTALL,
)
_ROW = re.compile(r"^  \[[A-Z]+\] .*$", re.MULTILINE)
_RATCHET_SECTION = re.compile(
    r"^=== Count Ratchets ===\n(?P<body>.*?)(?=^=== |\Z)", re.MULTILINE | re.DOTALL
)
_AT_THE_LIMIT = "[ERROR] count ratchet(s) did not finish inside the "
_OVER_A_CEILING = "[ERROR] count ratchet(s) failed: "


def only_ratchets_stopped_at_limit(log: str) -> bool:
    """Tell whether ``Count Ratchets`` alone blocked the gate, and only by its time limit.

    Returns:
        False also for a log that this cannot read: no list, or another count of rows.
    """
    blocking = list(_BLOCKING_LIST.finditer(log))
    sections = list(_RATCHET_SECTION.finditer(log))
    if len(blocking) != 1 or len(sections) != 1:
        return False
    rows = _ROW.findall(blocking[0]["rows"])
    body = sections[0]["body"]
    return (
        blocking[0]["count"] == "1"
        and len(rows) == 1
        and rows[0].startswith("  [FAIL] Count Ratchets ")
        and _AT_THE_LIMIT in body
        and _OVER_A_CEILING not in body
    )
