"""Whether a shell segment runs a build, or only holds the word "build"."""

from __future__ import annotations

import re
from itertools import pairwise, takewhile
from typing import TYPE_CHECKING

from .commands import flags, is_dry_run, place_flags

if TYPE_CHECKING:
    from .shell import Segment

_PROGRAMS = {"tsc", "msbuild", "webpack", "esbuild", "ninja", "build_all.py"}
_NODE = re.compile(r"(?:run|run-script|(?:turbo|nx)(?: run)?)?")
_TARGETS = re.compile(r"(?!-)(?:(?! -).)*")
_RUN = re.compile(r"(?:run)?")
_NOTHING = re.compile(r"")
_NO_FORM = re.compile(r"(?!)")
# The words that can stand between the program and its build verb. After other words, "build"
# can be a package, an image, a filter or an argument.
_LEADS = {
    "bun": _NODE,
    "cargo": re.compile(r"(?:\+\S+)?"),
    "docker": re.compile(r"(?:builder|buildx|compose|image)?"),
    "dotnet": _NOTHING,
    "go": _NOTHING,
    "gradle": _TARGETS,
    "gradlew": _TARGETS,
    "make": _TARGETS,
    "mvn": _TARGETS,
    "mvnw": _TARGETS,
    "next": _NOTHING,
    "npm": _NODE,
    "nx": _RUN,
    "pnpm": _NODE,
    "swift": _NOTHING,
    "turbo": _RUN,
    "uv": _NOTHING,
    "vite": _NOTHING,
    "yarn": _NODE,
}
_GRADLE = {"build", "assemble"}
_MAVEN = {"package", "compile", "install"}
_VERBS = {
    "dotnet": {"build", "publish"},
    "gradle": _GRADLE,
    "gradlew": _GRADLE,
    "make": {"all", "build"},
    "mvn": _MAVEN,
    "mvnw": _MAVEN,
}
# A program such as "build.sh", or the module "build" of Python.
_BUILD_FILE = re.compile(r"build(?:\.\w+)?")
# Flags that take no further word and do not change what the verb is.
_PLAIN_FLAG = re.compile(
    r"-(?:[Bkqrs]|j\d{0,3}|[DP]\S+)|--(?:batch-mode|bun|debug|frozen|locked|no-daemon|offline|quiet|"
    r"recursive|silent|verbose)|--(?:directory|file|prefix|project-dir)=.*"
)


def _verbs(segment: Segment) -> set[str]:
    return _VERBS.get(segment.program, {"build"})


# The words after the program, without the known flags.
def _words(segment: Segment) -> list[str]:
    places = place_flags(segment)
    return [
        word
        for before, word in pairwise(segment.argv)
        if before not in places and word not in places and not _PLAIN_FLAG.fullmatch(word)
    ]


# Whether the words have a known form up to the first build verb.
def _is_known_form(segment: Segment) -> bool:
    words, verbs = _words(segment), _verbs(segment)
    lead = list(takewhile(lambda word: word not in verbs, words))
    form = _LEADS.get(segment.program, _NO_FORM)
    return len(lead) < len(words) and form.fullmatch(" ".join(lead)) is not None


# Whether the segment starts a build.
def is_build(segment: Segment) -> bool:
    if is_dry_run(segment) or "--if-present" in flags(segment):
        return False
    if segment.program == "cmake":
        return "--build" in segment.argv
    bare_make = segment.program == "make" and not segment.argv[1:]
    return bare_make or segment.program in _PROGRAMS or _is_known_form(segment)


# Whether the segment can be a build, such as "build:web" or ":app:build", but does not say so in
# a known form.
def may_build(segment: Segment) -> bool:
    if is_dry_run(segment) or is_build(segment):
        return False
    words = _words(segment) if segment.program in _LEADS else []
    tasks = {part for word in words for part in word.split(":")}
    return bool(tasks & _verbs(segment)) or _BUILD_FILE.fullmatch(segment.program) is not None
