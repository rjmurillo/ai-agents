"""What the output of one tool call shows. Each fact is parsed at most once."""

from __future__ import annotations

import re
from functools import cached_property
from typing import TYPE_CHECKING

from . import commands, outputs, speech
from .calls import AGENT_TOOLS, READ_TOOLS, WRITE_TOOLS, CallFacts

if TYPE_CHECKING:
    from .model import JsonObject

_QUIET_TOOLS = READ_TOOLS | WRITE_TOOLS | AGENT_TOOLS

_CUT_MARK = re.compile(r"\b(?:truncated|omitted|output too (?:large|long))\b", re.IGNORECASE)
_READ_LIMITS = {"limit", "offset", "view_range"}


class Evidence(CallFacts):
    """Lazy facts about one call. Every fact here comes from output, never arguments."""

    @cached_property
    def rows(self) -> list[str]:
        """The output lines, without the ones that can be the command's own words."""
        own = speech.together(
            speech.spoken(segment, self.call.command) for segment in self.segments
        )
        if own is None:
            return []
        return [row for row in outputs.lines(self.call.output) if not own.holds(row)]

    @cached_property
    def text(self) -> str:
        """The output lines as one text."""
        return "\n".join(self.rows)

    @cached_property
    def nodes(self) -> list[JsonObject]:
        """Every JSON object in the output."""
        return outputs.objects(outputs.json_documents(self.text))

    @cached_property
    def totals(self) -> list[outputs.RunTotal]:
        """Every test-run total in the output, when only a test command can have made it."""
        return self.totals_of(self)

    def totals_of(self, ran: CallFacts) -> list[outputs.RunTotal]:
        """Read the totals that ``ran`` wrote, to this output or to the log that it shows.

        Returns:
            Every total in output order, or none when a filter can have changed them.
        """
        if not self.one_source or any(map(commands.changes_rows, ran.segments)):
            return []
        filters = [*self.segments, *ran.segments]
        return self._totals[not (self._is_cut or any(map(commands.drops_last_rows, filters)))]

    # Whether rows are missing from the output, by a size limit or because one part was read.
    @cached_property
    def _is_cut(self) -> bool:
        marked = self.call.truncated or _CUT_MARK.search(self.text) is not None
        return marked or not _READ_LIMITS.isdisjoint(self.call.args)

    @cached_property
    def _totals(self) -> dict[bool, list[outputs.RunTotal]]:
        return {whole: outputs.run_totals(self.rows, whole=whole) for whole in (True, False)}

    @cached_property
    def shows_failed_tests(self) -> bool:
        """Whether any test-run total in the output has failures, whatever its source is."""
        return any(total.failed for total in outputs.run_totals(self.rows))

    @cached_property
    def shas(self) -> set[str]:
        """SHAs in a named place. File reads and agent reports give none."""
        if self.call.name in _QUIET_TOOLS:
            return set()
        return outputs.placed_shas(self.rows, self.nodes)

    @cached_property
    def leading_shas(self) -> set[str]:
        """SHAs that start a line. They are commits only if ``lists_commits`` is true."""
        if self.call.name in _QUIET_TOOLS:
            return set()
        return outputs.leading_shas(self.rows)

    @cached_property
    def subject_shas(self) -> set[str]:
        """Short SHAs before a subject. They are commits unless ``lists_objects`` is true."""
        if self.call.name in _QUIET_TOOLS:
            return set()
        return outputs.subject_shas(self.rows)

    @cached_property
    def committed(self) -> dict[str, str]:
        """The last SHA that a ``git commit`` in this call printed, for each branch."""
        return outputs.commits(self.rows) if self.runs_git("commit") else {}

    @property
    def commits(self) -> list[str]:
        """The SHAs that a ``git commit`` in this call printed."""
        return list(self.committed.values())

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
        if self.call.name in _QUIET_TOOLS or self.reads_text:
            return []
        found = outputs.pull_states(self.nodes) if self.reads_pulls else []
        if self._merges:
            found.extend(outputs.merge_lines(self.rows))
        named = self.named_pull
        found = [outputs.PullState(item.number or named, item.state, item.shas) for item in found]
        return [item for item in [*found, *self.logged_merges] if item.number]

    @cached_property
    def logged_merges(self) -> list[outputs.PullState]:
        """The pull requests that a log of the remote default branch names."""
        # A file can hold an old log. A status file of the kernel holds none.
        files = any(not path.startswith("/proc/") for path in self._shown_files)
        return outputs.logged_merges(self.rows) if self.logged_branch and not files else []

    # Whether an output that proves no state still speaks against "``ref`` is ``state``".
    def doubts(self, ref: int, state: str) -> bool:
        named = self.named_pull if self.reads_pulls else 0
        states = outputs.pull_states(self.nodes)
        agrees = {state, "ENDED"} if state == "MERGED" else {state}
        return any((s.number or named) in {0, ref} and s.state not in agrees for s in states)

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
    def checks_complete(self) -> bool:
        """Whether the check list is whole: nothing filtered or cut it."""
        cut = self.call.truncated or len(self.check_segments) != 1 or not self._lists_only_checks
        cut = cut or any(
            segment.targets or not commands.lists_all_checks(segment)
            for segment in self.check_segments
        )
        # A pipe after a group or an inner shell cuts the list too.
        cut = cut or any(
            segment.after == "|"
            for segment in self.segments[self.segments.index(self.check_segments[0]) :]
        )
        named = all(row.name for row in self.checks)
        listed = any(segment.program == "gh" for segment in self.check_segments)
        return not cut and named and (listed or bool(self.nodes))

    @cached_property
    def checks_tallied(self) -> bool:
        """Whether the output counts the check runs by state, and no command cut the rows."""
        cut = self.call.truncated or any(map(commands.cuts_rows, self.segments))
        cut = cut or not self._lists_only_checks
        return not cut and not any(row.name for row in self.checks)

    @cached_property
    def logged_branch(self) -> str:
        """The remote default branch, such as ``origin/main``, when every log is one of it."""
        listed = filter(commands.lists_subjects, self.segments)
        names = {commands.logged_branch(segment) for segment in listed}
        return names.pop() if len(names) == 1 else ""
