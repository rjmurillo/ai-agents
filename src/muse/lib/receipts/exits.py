"""What the exit status of a call says about one of its commands."""

from __future__ import annotations

from itertools import starmap, takewhile
from typing import TYPE_CHECKING

from . import outputs

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .facts import Evidence
    from .shell import Segment


# Whether the call shows that all these commands of it ran and succeeded.
def all_succeeded(item: Evidence, segments: list[Segment]) -> bool:
    return item.call.success and all(succeeded(item, segment) for segment in segments)


# Whether a zero exit status of the call means that ``segment`` ran and succeeded.
def succeeded(item: Evidence, segment: Segment) -> bool:
    place = item.segments.index(segment)
    certain = all(s.before != "||" for s in item.segments[: place + 1])
    certain = certain and all(s.program != "exit" for s in item.segments[:place])
    chained = all(s.after == "&&" for s in item.segments[place:-1])
    lost = {segment.after, item.segments[-1].after} & {"|", "&"}
    return certain and chained and not lost and not item.call.unfinished


# Whether a nonzero exit status of the call can only come from ``segment``.
def failed(item: Evidence, segment: Segment) -> bool:
    if item.segments[-1] is not segment or segment.after in {"|", "&"} or item.call.unfinished:
        return False
    chain = takewhile(lambda s: s.after in {"&&", "||", "|", "&"}, reversed(item.segments[:-1]))
    if any(s.program in {"set", "exit"} for s in item.segments):
        return False  # An earlier command can end the call.
    cd_failed = any("cd: " in row for row in outputs.lines(item.call.output))
    return not cd_failed and all(earlier.program == "cd" for earlier in chain)


# Whether the newest call of every folder ended well. The newest call comes first.
def every_folder_succeeded(calls: Iterable[tuple[Evidence, list[Segment]]]) -> bool:
    newest: dict[str, tuple[Evidence, list[Segment]]] = {}
    for item, segments in calls:
        for segment in segments:
            newest.setdefault(segment.cwd, (item, segments))
    return all(starmap(all_succeeded, newest.values()))
