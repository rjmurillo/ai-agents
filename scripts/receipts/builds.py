"""Whether a shell segment runs a build, or only holds the word "build"."""

from __future__ import annotations

import re
from itertools import pairwise, takewhile
from typing import TYPE_CHECKING, NamedTuple

from .commands import flags, is_dry_run, place_flags

if TYPE_CHECKING:
    from .shell import Segment

_PROGRAMS = {"tsc", "msbuild", "webpack", "esbuild", "ninja", "build_all.py"}
_NODE = re.compile(r"(?:run|run-script|(?:turbo|nx)(?: run)?)?")
_TARGETS = re.compile(r"(?!-)(?:(?! -).)*")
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
    "make": {"all", "build"},
    "mvn": {"package", "compile", "install"},
}
# A word after ``make`` that names no target: a flag, the number after ``-j``, or a variable.
_NO_TARGET = re.compile(r"[-$].*|\d{1,4}|\w{1,80}[:+?]{0,3}=.*", re.DOTALL)
# Programs with many tasks that build. A wrapper such as "gradlew" can only add a doubt.
_TASK_RUNNERS = {"gradle", "gradlew", "mvn", "mvnw", "nx", "turbo"}
_BUILD_TASK = re.compile(
    r"(?:assemble|build|bundle|check|compile|deploy|install|package|publish|verify)\w{0,80}"
)
_PARTS = re.compile(r"[:=]")
# With one of these flags, a zero exit status does not say that a build ran.
_CAN_SKIP = {"--dry", "--graph", "--if-present"}
# A folder flag that ``shell`` did not read, as in ``make -j8 -C web build``. The folder is unknown.
_FOLDERS = {"-C", "--cwd", "--dir"}
# These start a script, and the script gets the flag "--dry-run". So it can still build.
_SCRIPT_RUNNERS = {"bun", "npm", "pnpm", "yarn"}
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
    if flags(segment) & _FOLDERS:
        return False
    words, verbs = _words(segment), _verbs(segment)
    lead = list(takewhile(lambda word: word not in verbs, words))
    form = _LEADS.get(segment.program, _NO_FORM)
    return len(lead) < len(words) and form.fullmatch(" ".join(lead)) is not None


# Whether the segment starts a build.
def is_build(segment: Segment) -> bool:
    if is_dry_run(segment) or flags(segment) & _CAN_SKIP:
        return False
    if segment.program == "cmake":
        return "--build" in segment.argv
    bare_make = segment.program == "make" and not segment.argv[1:]
    return bare_make or segment.program in _PROGRAMS or _is_known_form(segment)


# Whether a part of a word is a build verb, or a task that can build too, such as "assembleDebug".
# Each read of ``program`` copies the words, so this reads it once and not for each word.
def _names_build(segment: Segment, words: list[str]) -> bool:
    parts = {part for word in words for part in _PARTS.split(word)}
    can_build = segment.program in _TASK_RUNNERS and any(map(_BUILD_TASK.fullmatch, parts))
    return can_build or not parts.isdisjoint(_verbs(segment))


# Whether the segment can be a build, such as "build:web" or ":app:build", but does not say so in
# a known form.
def may_build(segment: Segment) -> bool:
    dry = is_dry_run(segment) and segment.program not in _SCRIPT_RUNNERS
    if dry or is_build(segment):
        return False
    words = _words(segment) if segment.program in _TASK_RUNNERS or segment.program in _LEADS else []
    named = _names_build(segment, words) or (
        segment.program == "make" and all(map(_NO_TARGET.fullmatch, words))
    )
    # ``docker compose up --build`` builds the images before it starts them.
    named = named or (segment.program.startswith("docker") and "--build" in segment.argv)
    return named or _BUILD_FILE.fullmatch(segment.program) is not None


class Builds(NamedTuple):
    """The build commands of one call: the clear ones, and those with an unknown form."""

    clear: list[Segment]
    unclear: list[Segment]


# The build commands among the segments of a call.
def find_builds(segments: list[Segment]) -> Builds:
    return Builds(
        clear=[segment for segment in segments if is_build(segment)],
        unclear=[segment for segment in segments if may_build(segment)],
    )
