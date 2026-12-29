"""One tool call with its parsed facts, each parsed at most once."""

from __future__ import annotations

import posixpath
from functools import cached_property
from typing import Any

from . import commands, outputs, shell
from .commands import git_verb
from .model import Receipt, ToolCall

SHELL_TOOLS = {"Bash", "bash", "shell", "powershell", "PowerShell"}
READ_TOOLS = {"Read", "view", "Grep", "Glob", "grep", "glob", "WebSearch", "WebFetch", "web_fetch"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "create", "edit", "str_replace"}
AGENT_TOOLS = {"Agent", "Task", "task", "Workflow", "SendMessage"}


class Evidence:
    """Lazy facts about one call. Every fact comes from output, never arguments."""

    def __init__(self, call: ToolCall) -> None:
        self.call = call

    @property
    def index(self) -> int:
        """The call's place in the session order."""
        return self.call.index

    @property
    def receipt(self) -> Receipt:
        """The citation that a stamp carries."""
        return Receipt(self.call.index, self.call.name)

    @cached_property
    def segments(self) -> list[shell.Segment]:
        """The simple commands of a shell call."""
        if self.call.name not in SHELL_TOOLS and not self.call.name.endswith("ctx_execute"):
            return []
        return shell.parse(self.call.command, self.call.cwd)

    @cached_property
    def rows(self) -> list[str]:
        """The output lines, without the ones that only repeat the call's own text."""
        return [row for row in outputs.lines(self.call.output) if not self._repeats(row.strip())]

    @cached_property
    def text(self) -> str:
        """The output lines as one text."""
        return "\n".join(self.rows)

    def _repeats(self, row: str) -> bool:
        return bool(row) and row in self._spoken

    @cached_property
    def _spoken(self) -> str:
        """The command text, when the command can print its own words back."""
        speaks = any(commands.prints_its_words(segment) for segment in self.segments)
        return self.call.command if speaks else ""

    @cached_property
    def nodes(self) -> list[dict[str, Any]]:
        """Every JSON object in the output."""
        return outputs.objects(outputs.json_documents(self.text))

    @cached_property
    def totals(self) -> list[outputs.TestTotal]:
        """Every test-run total in the output."""
        return outputs.test_totals(self.rows)

    @cached_property
    def test_segments(self) -> list[shell.Segment]:
        """The commands that start a test runner."""
        return [segment for segment in self.segments if commands.is_test(segment)]

    @cached_property
    def build_segments(self) -> list[shell.Segment]:
        """The commands that start a build."""
        return [segment for segment in self.segments if commands.is_build(segment)]

    @cached_property
    def shas(self) -> set[str]:
        """SHAs in commit positions. File reads and agent reports give none."""
        if self.call.name in READ_TOOLS | WRITE_TOOLS | AGENT_TOOLS:
            return set()
        return outputs.placed_shas(self.rows, self.nodes)

    @cached_property
    def commits(self) -> list[str]:
        """The SHAs that a ``git commit`` in this call printed."""
        return outputs.commits(self.rows) if self.runs_git("commit") else []

    @cached_property
    def push(self) -> outputs.Push | None:
        """The result of a real ``git push`` in this call."""
        return outputs.push_result(self.rows) if self.runs_git("push") else None

    @cached_property
    def _merges(self) -> bool:
        return any(
            segment.program == "merge_pr.py"
            or (segment.program == "gh" and segment.argv[1:3] == ["pr", "merge"])
            for segment in self.segments
        )

    @cached_property
    def pulls(self) -> list[outputs.PullState]:
        """The pull request states this call reports."""
        if self.call.name in READ_TOOLS | WRITE_TOOLS | AGENT_TOOLS or self.reads_text:
            return []
        found = outputs.pull_states(self.nodes)
        if self._merges:
            found.extend(outputs.merge_lines(self.rows))
        named = self.named_pull
        found = [outputs.PullState(item.number or named, item.state, item.shas) for item in found]
        if self._logs_default_branch:
            found.extend(outputs.logged_merges(self.rows))
        return [item for item in found if item.number]

    @cached_property
    def opened(self) -> list[int]:
        """The PR numbers that a create command printed."""
        scripts = {"new_pr.py", "new_validated_pr.py"}
        made = any(
            segment.program in scripts
            or (segment.program == "gh" and segment.argv[1:3] == ["pr", "create"])
            for segment in self.segments
        )
        tool = self.call.name.endswith(("pull_request_create", "create_pull_request"))
        return outputs.pull_numbers(self.rows) if made or tool else []

    @cached_property
    def checks(self) -> list[outputs.CheckRow]:
        """The check runs, only from ``gh pr checks`` or ``get_pr_checks.py``."""
        if not self.check_segments:
            return []
        return outputs.check_rows(self.rows, self.nodes) or outputs.check_tally(
            self.rows, self.nodes
        )

    @cached_property
    def check_segments(self) -> list[shell.Segment]:
        """The commands that list check runs."""
        return [segment for segment in self.segments if commands.lists_checks(segment)]

    @cached_property
    def checks_complete(self) -> bool:
        """Whether the check list is whole: nothing filtered or cut it."""
        if self.call.truncated or len(self.check_segments) != 1:
            return False
        segment = self.check_segments[0]
        if segment.after == "|" or segment.targets or commands.filters_checks(segment):
            return False
        tallied = any(not row.name for row in self.checks)
        return not tallied and (segment.program == "gh" or bool(self.nodes))

    @cached_property
    def deploys(self) -> bool:
        """Whether a command in this call deploys or publishes."""
        return any(commands.is_deploy(segment) for segment in self.segments)

    def runs_git(self, verb: str) -> bool:
        """Whether this call runs ``git <verb>``. A dry run does not count."""
        return any(
            git_verb(segment) == verb and not commands.is_dry_run(segment)
            for segment in self.segments
        )

    @cached_property
    def reads_text(self) -> bool:
        """Whether the call only shows text that some other source wrote."""
        programs = {segment.program for segment in self.segments}
        return bool(programs) and programs <= commands.TEXT_PROGRAMS

    @cached_property
    def _logs_default_branch(self) -> bool:
        refs = {"origin/main", "origin/master", "origin/HEAD", "FETCH_HEAD"}
        return any(
            git_verb(segment) == "log" and _last_ref(segment.argv) in refs
            for segment in self.segments
        )

    @cached_property
    def named_pull(self) -> int:
        """The PR number in the arguments. It only labels a state the output shows."""
        for key in ("pull_number", "pullNumber", "number", "pull_request"):
            value = self.call.args.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        numbers = {number for segment in self.segments for number in _pull_words(segment.argv)}
        return numbers.pop() if len(numbers) == 1 else 0


def _last_ref(argv: list[str]) -> str:
    words = [word for word in argv[2:] if not word.startswith("-")]
    ref = words[0] if words else ""
    return ref.rsplit("..", 1)[-1]


def _pull_words(argv: list[str]) -> list[int]:
    flags = {"--pull-request", "--pr", "--number", "-PullRequest"}
    found = [int(b) for a, b in zip(argv, argv[1:], strict=False) if a in flags and b.isdecimal()]
    if argv[1:2] == ["pr"]:
        found.extend(int(word) for word in argv[3:4] if word.isdecimal())
    return found


def log_paths(segment: shell.Segment) -> set[str]:
    """The file paths that a segment reads as text, made absolute."""
    if segment.program not in commands.TEXT_PROGRAMS:
        return set()
    words = [word for word in segment.argv[1:] if not word.startswith("-")]
    return {path for path in (shell.resolve(word, segment.cwd) for word in words) if path}


def basename(path: str) -> str:
    """The last part of a path in either separator style."""
    return posixpath.basename(path.replace("\\", "/"))
