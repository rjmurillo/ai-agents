"""What the exit status of a call says about one of its commands."""

from __future__ import annotations

from itertools import dropwhile, starmap, takewhile
from typing import TYPE_CHECKING

from . import builds, outputs

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from .facts import Evidence
    from .shell import Segment


# Whether the call shows that all these commands of it ran and succeeded.
def all_succeeded(item: Evidence, segments: list[Segment]) -> bool:
    return item.call.success and all_certain(item, segments)


# Whether a zero exit status of the call means that all these commands ran and succeeded.
def all_certain(item: Evidence, segments: list[Segment]) -> bool:
    known = set(map(id, certain(item)))
    return all(id(segment) in known for segment in segments)


# The commands that ran and succeeded when the exit status of the call is zero: the last ones
# that ``&&`` joins. One pass, because a call can hold thousands of commands.
def certain(item: Evidence) -> list[Segment]:
    if item.call.unfinished or not item.segments or item.segments[-1].after in {"|", "&"}:
        return []
    *earlier, last = item.segments
    chain = [last, *takewhile(lambda s: s.after == "&&", reversed(earlier))]
    before = item.segments[: len(item.segments) - len(chain)]
    if any(s.before == "||" or s.program == "exit" for s in before):
        return []
    found = list(takewhile(lambda s: s.before != "||", reversed(chain)))
    after_exit = list(dropwhile(lambda s: s.program != "exit", found))
    return found[: len(found) - len(after_exit) + 1]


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


# Whether the newest build of every folder ended well.
def every_build_succeeded(calls: Iterable[Evidence]) -> bool:
    return every_folder_succeeded(_builds(calls))


# The builds of each call. An unclear build can add a doubt, but it settles no folder.
def _builds(calls: Iterable[Evidence]) -> Iterator[tuple[Evidence, list[Segment]]]:
    for item in calls:
        unclear = builds.unclear_builds(item)
        if unclear and not all_succeeded(item, unclear):
            yield item, unclear
        yield item, item.build_segments
