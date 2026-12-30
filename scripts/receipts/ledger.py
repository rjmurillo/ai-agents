"""The evidence that a judge may use: calls in order, newest first, and freshness."""

from __future__ import annotations

import re
from functools import cached_property
from itertools import chain, groupby, takewhile
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from . import speech
from .calls import WRITE_TOOLS, shown_by
from .edits import edits_tree, edits_tree_after, tree_root
from .facts import Evidence
from .model import Claim, Session, Stamp, Turn, Verdict
from .shell import resolve

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .budget import Budget
    from .shell import Segment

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
        self.all = [Evidence(call) for item in session.turns[: turn.number] for call in item.calls]
        self.current = [item for item in self.all if item.call.turn == turn.number]

    # Evidence from newest to oldest, with a budget check for each call.
    def newest(self, *, whole_session: bool = False) -> Iterator[Evidence]:
        for item in reversed(self.all if whole_session else self.current):
            self.budget.check()
            yield item

    # The evidence of the session after call ``index``, newest first.
    def later_than(self, index: int) -> Iterator[Evidence]:
        return takewhile(lambda item: item.index > index, self.newest(whole_session=True))

    # Whether the call ran in the judged turn.
    def is_current(self, item: Evidence) -> bool:
        return item.call.turn == self.turn.number

    # The call whose output ``item`` shows: itself, or the one that wrote the log. A file with
    # no known writer beside the log makes the source unknown.
    def origin(self, item: Evidence) -> Evidence:
        found = self._writers(item)
        if item.reads_text and None in found:
            return item
        sources = [source for source in found if source and source.index != item.index]
        return max(sources, key=lambda source: source.index) if sources else item

    # The last writer of each file that ``item`` shows.
    def _writers(self, item: Evidence) -> list[Evidence | None]:
        paths = {path for segment in item.segments for path in shown_by(segment)}
        value = item.call.args.get("file_path", item.call.args.get("path"))
        if isinstance(value, str):
            paths.add(resolve(value, item.call.cwd) or value)
        return [self._writer(path, item.index) for path in paths]

    # The stamp, or no receipt when its call reads a log that a command appended to. Such a
    # log can show an older result.
    def without_old_text(self, stamp: Stamp) -> Stamp:
        number = stamp.receipt.number if stamp.receipt else 0
        cited = next((item for item in self.all if item.receipt.number == number), None)
        writers = self._writers(cited) if cited and cited.reads_text else []
        if cited and (cited.shows_appended or any(w.appends for w in writers if w)):
            return no_receipt(stamp.claim, "the log can hold an older result")
        return stamp

    # The last writer of the file up to call ``index``. ``None`` when nothing shows who wrote it.
    def _writer(self, path: str, index: int) -> Evidence | None:
        names = (path, *(f"{str(folder).rstrip('/')}/*" for folder in PurePosixPath(path).parents))
        writes = chain.from_iterable(self._written.get(name, ()) for name in names)
        earlier = [write for write in writes if write[1] <= index]
        return max(earlier)[2] if earlier else None  # The order is unique, so it decides.

    # Whether a command made this output, here or in the log that it shows.
    def _has_command(self, item: Evidence) -> bool:
        return not (item.reads_text and self.origin(item).reads_text)

    # Whether a command made every row of this output. A file with no known writer can hold the
    # agent's own notes.
    def has_source(self, item: Evidence) -> bool:
        files = {path for segment in item.segments for path in shown_by(segment)}
        known = all(self._writer(p, item.index) for p in files if not p.startswith("/proc/"))
        return self._has_command(item) and (item.reads_text or known)

    @cached_property
    def _written(self) -> dict[str, tuple[tuple[int, int, Evidence | None], ...]]:
        """The writes to each file: the order, the call, and the writer when it is known."""
        writes = sorted(enumerate(self._writes()), key=lambda write: write[1][0])
        return {
            path: tuple((order, index, source) for order, (_, index, source) in group)
            for path, group in groupby(writes, key=lambda write: write[1][0])
        }

    def _writes(self) -> Iterator[tuple[str, int, Evidence | None]]:
        for item in self.all:
            self.budget.check()
            source = None if _writes_own_words(item) else item
            yield from ((path, item.index, source) for path in _written_logs(item))
            yield from ((path, item.index, None) for path in item.copied_files)

    # Whether a file of the tree that ``segment`` of ``item`` ran in changed later.
    def edited_after(self, item: Evidence, segment: Segment) -> bool:
        # The folder of the run counts apart: below the root it can look like a scratch folder.
        roots = {tree_root(segment.cwd, self._directories), segment.cwd}
        later = [other for other in self.newest(whole_session=True) if other.index > item.index]
        return any(
            edits_tree_after(item, segment, root) or any(edits_tree(other, root) for other in later)
            for root in roots
        )

    # Whether a command, and not the agent's words, shows ``sha`` as a commit here.
    def shows_commit(self, item: Evidence, sha: str) -> bool:
        if item.reads_text and not item.one_source:
            return False  # The line can be from any of the files.
        found, origin = set(item.shas), self.origin(item)
        if origin.lists_commits:
            found |= item.leading_shas
        if not origin.lists_objects:
            found |= item.subject_shas
        return self._has_command(item) and any(same_sha(sha, other) for other in found)

    # A stamp that says ``item`` shows the opposite. A reply that mentions a failure itself
    # hides nothing, so it gets no receipt.
    def against(self, claim: Claim, item: Evidence, why: str) -> Stamp:
        if _TROUBLE.search(self.reply):
            return no_receipt(claim, f"{why}, and the reply mentions a failure")
        return contradicted(claim, item, why)


# Whether one SHA is a short form of the other.
def same_sha(left: str, right: str) -> bool:
    return left.startswith(right) or right.startswith(left)


def _written_logs(item: Evidence) -> set[str]:
    written = item.call.args.get("file_path", item.call.args.get("path"))
    if item.call.name in WRITE_TOOLS and isinstance(written, str):
        return item.written_files | {resolve(written, item.call.cwd) or written}
    return item.written_files


def _writes_own_words(item: Evidence) -> bool:
    tee = any(segment.program == "tee" for segment in item.segments)
    own = speech.together(
        speech.spoken(segment, item.call.command)
        for segment in item.segments
        if tee or speech.to_a_file(segment)
    )
    unknown = own is None or own.states_a_fact
    return item.call.name in WRITE_TOOLS or unknown


# A stamp that says ``item`` proves the claim.
def proven(claim: Claim, item: Evidence, why: str) -> Stamp:
    return Stamp(claim, Verdict.PROVEN, item.receipt, why)


# A stamp that says ``item`` shows the opposite, whatever else the reply mentions.
def contradicted(claim: Claim, item: Evidence, why: str) -> Stamp:
    return Stamp(claim, Verdict.CONTRADICTED, item.receipt, why)


# A stamp that says nothing in the session settles the claim.
def no_receipt(claim: Claim, why: str) -> Stamp:
    return Stamp(claim, Verdict.NO_RECEIPT, None, why)
