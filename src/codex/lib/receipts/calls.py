"""What one tool call is, read from its name and its arguments."""

from __future__ import annotations

import posixpath
import re
from functools import cached_property
from itertools import pairwise

from . import builds, commands, shell
from .commands import git_verb
from .model import Receipt, ToolCall, whole_number

SHELL_TOOLS = {"Bash", "bash", "shell", "powershell", "PowerShell"}
READ_TOOLS = {"Read", "view", "Grep", "Glob", "grep", "glob", "WebSearch", "WebFetch", "web_fetch"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "create", "edit", "str_replace"}
WHOLE_FILE_TOOLS = {"Write", "create"}  # The call does not show the older text.
_ROW_COUNT_FLAGS = {"-A", "-B", "-C", "-m"}
_PATTERN_NEXT = re.compile(r"-[A-Za-z]{0,6}[ef]|--(?:regexp|file|expression)")
# Flags of ``cp``, ``mv`` and ``install`` whose next word is no source.
_COPY_VALUES = {"-m", "-o", "-g", "-S", "--mode", "--owner", "--group", "--suffix"}
# ``-t DIR``, ``-tDIR`` and ``-vtDIR``. The letters of ``_COPY_VALUES`` take the rest as value.
_FOLDER_FLAG = re.compile(
    r"-(?:(?![mogSt])[A-Za-z]){0,8}t(.{0,400})|--t[a-z-]{1,20}(?:=(.{1,400}))?"
)
_PULL_DIGITS = 7
AGENT_TOOLS = {"Agent", "Task", "task", "Workflow", "SendMessage"}


class CallFacts:
    """Lazy facts about the command of one call. None of them proves a claim."""

    def __init__(self, call: ToolCall) -> None:
        self.call = call

    @property
    def index(self) -> int:
        """The call's place in the session order."""
        return self.call.number

    @property
    def receipt(self) -> Receipt:
        """The citation that a stamp carries."""
        return Receipt(self.call.number, self.call.name)

    @property
    def _is_shell(self) -> bool:
        return self.call.name in SHELL_TOOLS or self.call.name.endswith("ctx_execute")

    @cached_property
    def segments(self) -> list[shell.Segment]:
        """The simple commands of a shell call."""
        if not self._is_shell:
            return []
        return shell.parse(self.call.command, self.call.cwd)

    @cached_property
    def test_segments(self) -> list[shell.Segment]:
        """The commands that start a test runner."""
        return [segment for segment in self.segments if commands.is_test(segment)]

    @cached_property
    def build_segments(self) -> list[shell.Segment]:
        """The commands that start a build."""
        return [segment for segment in self.segments if builds.is_build(segment)]

    @cached_property
    def unclear_builds(self) -> list[shell.Segment]:
        """The commands that can be a build, but do not say so in a known form."""
        return [segment for segment in self.segments if builds.may_build(segment)]

    @cached_property
    def lists_objects(self) -> bool:
        """Whether a git command in this call can print IDs that are no commits."""
        return any(commands.lists_objects(segment) for segment in self.segments)

    @cached_property
    def lists_commits(self) -> bool:
        """Whether a line of this call's output starts with a commit, not with a blob or a hash."""
        listed = any(commands.lists_commits(segment) for segment in self.segments)
        return not self._is_shell or (listed and not self.lists_objects)

    @cached_property
    def check_segments(self) -> list[shell.Segment]:
        """The commands that list check runs."""
        return [segment for segment in self.segments if commands.lists_checks(segment)]

    @cached_property
    def deploy_segments(self) -> list[shell.Segment]:
        """The commands that deploy or publish."""
        return [segment for segment in self.segments if commands.is_deploy(segment)]

    @cached_property
    def reads_pulls(self) -> bool:
        """Whether a pull request command is the one source of the states in this output."""
        if not self.segments:
            return "pull_request" in self.call.name
        asked = [segment for segment in self.segments if commands.reads_pulls(segment)]
        others = [segment for segment in self.segments if segment not in asked]
        quiet = all(commands.shows_no_result(segment) for segment in others)
        return bool(asked) and quiet and not self._shown_files

    # Whether this call runs ``git <verb>``. A dry run does not count.
    def runs_git(self, verb: str) -> bool:
        return any(
            git_verb(segment) == verb and not commands.is_dry_run(segment)
            for segment in self.segments
        )

    @cached_property
    def reads_text(self) -> bool:
        """Whether the call only shows text that some other source wrote."""
        programs = {segment.program for segment in self.segments} - commands.SILENT_PROGRAMS
        return bool(self.segments) and programs <= commands.TEXT_PROGRAMS | commands.SHOWS_FILES

    @cached_property
    def written_files(self) -> set[str]:
        """The files that this shell call sent output to."""
        found = {self.call.log_path} if self.call.log_path else set()
        for segment in self.segments:
            found.update(shell.resolve(target, segment.cwd) for target in _targets(segment))
        return found - {"", "/dev/null"}

    @cached_property
    def appends(self) -> bool:
        """Whether a file that this call wrote to can also hold older text."""
        added = {"-a", "--append"}
        return any(
            segment.appends or (segment.program == "tee" and added & commands.flags(segment))
            for segment in self.segments
        )

    @property
    def shows_appended(self) -> bool:
        """Whether this call shows a file and also appends to one."""
        return self.appends and bool(self._shown_files)

    @cached_property
    def copied_files(self) -> set[str]:
        """The files that ``cp``, ``mv``, ``install`` or ``sed -i`` gave text.

        Nothing shows who wrote that text. ``folder/*`` stands for everything below a folder.
        """
        copies = [s for s in self.segments if s.program in {"cp", "mv", "install"}]
        found = {path for segment in copies for path in _placed(segment)}
        for segment in self.segments:
            edited = commands.edited_in_place(segment)
            found.update(shell.resolve(word, segment.cwd) for word in edited)
        return found - {""}

    @cached_property
    def _shown_files(self) -> set[str]:
        return {path for segment in self.segments for path in shown_by(segment)}

    # Whether the output can hold rows of a file that this call did not write. A status file of
    # the kernel holds no command result.
    @cached_property
    def _shows_other_text(self) -> bool:
        files = {path for path in self._shown_files if not path.startswith("/proc/")}
        return self.shows_appended or not files <= self.written_files

    @property
    def one_source(self) -> bool:
        """Whether the runs of this call, or one file, are the only source of a result line.

        A command that is not known to be quiet can show an older result, so it counts as a
        second source.
        """
        if any(map(commands.changes_rows, self.segments)):
            return False
        if self.reads_text:
            return len(self._shown_files) <= 1
        return self._shows_only([*self.test_segments, *self.build_segments])

    @property
    def shows_deploy(self) -> bool:
        """Whether a deploy line can only come from the runs of this call."""
        runs = [*self.test_segments, *self.build_segments, *self.deploy_segments]
        return not self.reads_text and self._shows_only(runs)

    @property
    def _lists_only_checks(self) -> bool:
        """Whether a check row can only come from the check list of this call."""
        pulls = [segment for segment in self.segments if commands.reads_pulls(segment)]
        states = [s for s in pulls if not any("statusCheckRollup" in word for word in s.argv)]
        return self._shows_only([*self.check_segments, *states])

    # Whether no command except ``runs`` can print a result line.
    def _shows_only(self, runs: list[shell.Segment]) -> bool:
        named = {target for segment in self.segments for target in _targets(segment)}
        quiet = all(commands.shows_no_result(s) for s in self.segments if s not in runs)
        return quiet and not self.shows_appended and self._shown_files <= self.written_files | named

    @cached_property
    def named_pull(self) -> int:
        """The PR number in the arguments. It only labels a state the output shows."""
        keys = ("pull_number", "pullNumber", "number", "pull_request")
        values = filter(None, (whole_number(self.call.args.get(key)) for key in keys))
        asked = [s for s in self.segments if commands.reads_pulls(s) or s.argv[1:2] == ["pr"]]
        words = [set(_pull_words(segment.argv)) for segment in self.segments]
        known = set[int]().union(*words)
        # One command without a number can print the state of any pull request.
        unnamed = any(not _pull_words(segment.argv) for segment in asked)
        return next(values, known.pop() if len(known) == 1 and not unnamed else 0)


def _pull_words(argv: list[str]) -> list[int]:
    flags = {"--pull-request", "--pr", "--number", "-PullRequest"}
    words = [value for flag, value in pairwise(argv) if flag in flags]
    words += argv[3:4] if argv[1:2] == ["pr"] else []
    return [int(word) for word in words if word.isdecimal() and len(word) <= _PULL_DIGITS]


def _operands(segment: shell.Segment) -> list[str]:
    return [w for w in segment.argv[1:] if w[:1] != "-" and not w.lstrip("+").isdecimal()]


# The files that a segment sends output to, as the command names them.
def _targets(segment: shell.Segment) -> list[str]:
    tee = segment.argv[1:] if segment.program == "tee" else []
    return [*segment.targets, *(word for word in tee if not word.startswith("-"))]


# Whether the word after ``flag`` is a number of rows or a pattern, and not a file.
def _takes_value(segment: shell.Segment, flag: str) -> bool:
    return flag in _ROW_COUNT_FLAGS or (
        segment.program != "jq" and _PATTERN_NEXT.fullmatch(flag) is not None
    )


# The files whose text the segment prints. An unknown path stays as written.
def shown_by(segment: shell.Segment) -> set[str]:
    words = _operands(segment) if segment.program in commands.SHOWS_FILES else []
    if segment.program in commands.TAKES_PATTERN:
        pairs = pairwise(segment.argv)
        words = [w for flag, w in pairs if w[:1] != "-" and not _takes_value(segment, flag)]
        words = words if commands.has_pattern_flag(segment) else words[1:]
    if segment.program != "wc":
        words += [word for word in segment.sources if word != "/dev/null"]
    return {shell.resolve(word, segment.cwd) or word for word in words}


# The sources and the target of ``cp a b`` and of ``cp -t b a``.
def copy_sides(segment: shell.Segment) -> tuple[list[str], str]:
    pairs = pairwise(segment.argv)
    words = [w for flag, w in pairs if w[:1] != "-" and flag not in _COPY_VALUES] or [""]
    for flag, following in pairwise([*segment.argv, ""]):
        if named := _FOLDER_FLAG.fullmatch(flag):
            target = named.group(1) or named.group(2) or following
            return [word for word in words if word != target], target
    return words[:-1], words[-1]


# Where a copy can put its files. A glob or a folder copy can fill the whole target.
def _placed(segment: shell.Segment) -> set[str]:
    sources, target = copy_sides(segment)
    folder = segment.program == "mv" or any(set(f) & set("rRa") for f in commands.flags(segment))
    names = {"*"} if folder else {basename(source) or "*" for source in sources}
    names = {"*" if set(name) & set("*?[{$") else name for name in names}
    return {
        shell.resolve(path, segment.cwd) for path in (target, *(f"{target}/{n}" for n in names))
    }


# The last part of a path in either separator style.
def basename(path: str) -> str:
    return posixpath.basename(path.replace("\\", "/"))
