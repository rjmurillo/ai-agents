"""The evidence that a judge may use: calls in order, newest first, and freshness."""

from __future__ import annotations

import re
from collections.abc import Iterator

from .budget import Budget
from .edits import edits_tree, tree_root
from .evidence import Evidence, log_paths
from .model import Claim, Session, Stamp, Turn, Verdict

_TROUBLE = re.compile(
    r"\b(?:fail(?:s|ed|ing|ures?)?|red|broken?|breaks?|errors?|flak[ey]s?|mutat\w{0,10}|negative"
    r"|regress\w{0,10})\b",
    re.IGNORECASE,
)


class Ledger:
    """The session's evidence up to one turn. Facts parse on first use."""

    def __init__(self, session: Session, turn: Turn, budget: Budget) -> None:
        self.turn = turn
        self.budget = budget
        self.reply = turn.reply
        self._directories = session.directories
        self.all = [Evidence(call) for item in session.turns[: turn.index] for call in item.calls]
        self.current = [item for item in self.all if item.call.turn == turn.index]
        self._logs: dict[str, Evidence] | None = None

    def newest(self, *, whole_session: bool = False) -> Iterator[Evidence]:
        """Evidence from newest to oldest, with a budget check for each call."""
        for item in reversed(self.all if whole_session else self.current):
            self.budget.check()
            yield item

    def is_current(self, item: Evidence) -> bool:
        """Whether the call ran in the judged turn."""
        return item.call.turn == self.turn.index

    def origin(self, item: Evidence) -> Evidence:
        """The call whose output ``item`` shows: itself, or the one that wrote the log."""
        paths = {path for segment in item.segments for path in log_paths(segment)}
        value = item.call.args.get("file_path", item.call.args.get("path"))
        if isinstance(value, str):
            paths.add(value)
        logs = self._log_index()
        sources = [logs[path] for path in paths if path in logs and logs[path].index < item.index]
        return max(sources, key=lambda source: source.index) if sources else item

    def has_source(self, item: Evidence) -> bool:
        """Whether a command made this output, here or in the log that it shows."""
        return not item.reads_text or self.origin(item) is not item

    def _log_index(self) -> dict[str, Evidence]:
        if self._logs is None:
            self._logs = {}
            for item in self.all:
                self.budget.check()
                for path in _written_logs(item):
                    self._logs[path] = item
        return self._logs

    def edited_after(self, item: Evidence, cwd: str) -> bool:
        """Whether a later call changed a file of the tree that ``item`` ran in."""
        root = tree_root(cwd, self._directories)
        for later in self.all:
            if later.index > item.index:
                self.budget.check()
                if edits_tree(later, root):
                    return True
        return False

    @property
    def admits_trouble(self) -> bool:
        """Whether the reply itself mentions a failure."""
        return bool(_TROUBLE.search(self.reply))


def _written_logs(item: Evidence) -> set[str]:
    found = {item.call.log_path} if item.call.log_path else set()
    for segment in item.segments:
        targets = list(segment.targets)
        if segment.program == "tee":
            targets.extend(word for word in segment.argv[1:] if not word.startswith("-"))
        for target in targets:
            if target != "/dev/null":
                found.add(target if target.startswith("/") else f"{segment.cwd}/{target}")
    return found


def proven(claim: Claim, item: Evidence, why: str) -> Stamp:
    """A stamp that says ``item`` proves the claim."""
    return Stamp(claim, Verdict.PROVEN, item.receipt, why)


def contradicted(claim: Claim, item: Evidence, why: str) -> Stamp:
    """A stamp that says ``item`` shows the opposite."""
    return Stamp(claim, Verdict.CONTRADICTED, item.receipt, why)


def no_receipt(claim: Claim, why: str) -> Stamp:
    """A stamp that says nothing in the session settles the claim."""
    return Stamp(claim, Verdict.NO_RECEIPT, None, why)
