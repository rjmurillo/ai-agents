"""Whether a shell segment runs a build, or only holds the word "build"."""

from __future__ import annotations

import re
from itertools import pairwise, takewhile
from typing import TYPE_CHECKING

from .commands import is_dry_run, place_flags

if TYPE_CHECKING:
    from .shell import Segment

_PROGRAMS = {"tsc", "msbuild", "webpack", "esbuild", "ninja", "build_all.py"}
_NODE = re.compile(r"(?:run|run-script|(?:turbo|nx)(?: run)?)?")
_TARGETS = re.compile(r"(?!-)(?:(?! -).)*")
_NOTHING = re.compile(r"")
# The words that can stand between the program and its build verb. After other words, "build"
# can be a package, an image, a filter or an argument.
_LEADS = {
    "bun": _NODE,
    "cargo": re.compile(r"(?:\+\S+)?"),
    "docker": re.compile(r"(?:builder|buildx|compose|image)?"),
    "dotnet": _NOTHING,
    "go": _NOTHING,
    "gradle": _TARGETS,
    "make": _TARGETS,
    "mvn": _TARGETS,
    "next": _NOTHING,
    "npm": _NODE,
    "pnpm": _NODE,
    "swift": _NOTHING,
    "uv": _NOTHING,
    "vite": _NOTHING,
    "yarn": _NODE,
}
_VERBS = {
    "dotnet": {"build", "publish"},
    "gradle": {"build", "assemble"},
    "mvn": {"package", "compile", "install"},
    "make": {"all", "build"},
}
# Flags that take no further word and do not change what the verb is.
_PLAIN_FLAG = re.compile(
    r"-(?:[BDkqrs]|j\d{0,3}|[DP]\S+)|--(?:batch-mode|bun|debug|frozen|locked|no-daemon|offline|quiet|"
    r"recursive|silent|verbose)|--(?:directory|file|prefix|project-dir)=.*"
)


# The words before the first build verb, without the known flags. None when there is no verb.
def _lead(segment: Segment) -> str | None:
    if segment.program not in _LEADS:
        return None
    verbs, places = _VERBS.get(segment.program, {"build"}), place_flags(segment)
    words = [
        word
        for before, word in pairwise(segment.argv)
        if before not in places and word not in places and not _PLAIN_FLAG.fullmatch(word)
    ]
    lead = list(takewhile(lambda word: word not in verbs, words))
    return " ".join(lead) if len(lead) < len(words) else None


# Whether the segment starts a build.
def is_build(segment: Segment) -> bool:
    if is_dry_run(segment) or "--if-present" in segment.argv:
        return False
    if segment.program == "cmake":
        return "--build" in segment.argv
    bare_make = segment.program == "make" and not segment.argv[1:]
    lead = _lead(segment)
    clear = lead is not None and _LEADS[segment.program].fullmatch(lead) is not None
    return clear or bare_make or segment.program in _PROGRAMS


# Whether the segment holds a build verb in a place that does not say that a build runs.
def may_build(segment: Segment) -> bool:
    return _lead(segment) is not None and not is_dry_run(segment) and not is_build(segment)
