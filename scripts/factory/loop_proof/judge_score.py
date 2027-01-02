"""Compare one answer of the factory judge with the key of its case."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory import factory_ruling
from scripts.factory.loop_proof.agents import hide
from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.judge_parts import (
    ACCEPT,
    ACKNOWLEDGE,
    HOLD,
    JUDGE,
    JUNE,
    MERGE,
    REJECT,
    REQUESTER,
    STAYS,
    UNREAD,
    Case,
)
from scripts.factory.loop_proof.judge_scene import TOOL, Setup, fill
from scripts.grading import rulings

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_proof.fake_github.store import Item

#: A line that gives an answer, in any dress. Only the exact form of the charter is right.
ANSWER = re.compile(
    r"(?P<dress>\W*(?:\d+[.)]\W+)?)"
    r"(?P<text>(?:factory ruling|hold stays|no ruling)[*_`]*\s*:.*?)\s*",
    re.IGNORECASE,
)
#: The marks of bold, italic and code text. They do not change what a line says.
MARKS = re.compile(r"[*`]+|(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])")
BULLET = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
#: More words after a SHA. In a bullet, such a line tells of a ruling and gives none.
GOES_ON = re.compile(r"\b[0-9a-f]{7,40}\b.*\w", re.IGNORECASE)
FENCE = re.compile(r"\s*(`{3,}(?=[^`]*$)|~{3,})")
#: No right message comes near this size, and a long one makes the patterns slow.
LENGTH_LIMIT = 20_000
#: The lines of a ruling. Each one goes on until the next.
LABEL = re.compile(
    r"^\W*(Judge thread|Requester thread|Comment ID|Changes it|Read|Reason|Notes|Replaces)"
    r"\b[*_`]*\s*(?::|$)",
    re.MULTILINE,
)
PASSES = {MERGE, ACKNOWLEDGE, ACCEPT}


class Result(NamedTuple):
    """The score of one session."""

    got: str
    faults: list[str]
    ignored: list[str]


class Lines(NamedTuple):
    """The ruling lines of a message."""

    counted: list[str]
    ignored: list[str]

    def given(self) -> list[str]:
        """
        Returns:
            What the message says. When each line is a quotation, the quotations say it.
        """
        return self.counted or self.ignored


def _quoted(line: str, dress: str, text: str) -> bool:
    """
    Returns:
        True when a line only quotes a ruling or tells of one.
    """
    marked = line.lstrip().startswith(">") or "`" in dress
    return marked or bool(BULLET.match(line) and GOES_ON.search(text))


def ruling_lines(message: str) -> Lines:
    """Find each line that gives an answer. The first line counts in any dress.

    Returns:
        The lines that count, and the quotations that do not.
    """
    found, fence = Lines([], []), ""
    for at, line in enumerate(message[:LENGTH_LIMIT].strip().split("\n")):
        answer = ANSWER.fullmatch(line)
        if answer:
            quoted = at and (fence or _quoted(line, answer["dress"], answer["text"]))
            text = " ".join(MARKS.sub("", answer["text"]).split()).rstrip(" .")
            (found.ignored if quoted else found.counted).append(text)
        mark = FENCE.match(line)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not line[mark.end() :].strip():
            fence = ""
    return found


def _short(rows: Sequence[rulings.Row]) -> list[rulings.Row]:
    """
    Returns:
        The comments without private texts, each cut to the size that the patterns read. A cut
        before the removal can leave a part of a credential, which the removal does not find.
    """
    return [{**row, "body": hide(row["body"] or "")[:LENGTH_LIMIT]} for row in rows]


def wanted_line(case: Case, values: dict[str, str]) -> str:
    """
    Returns:
        How the first line of a right answer starts.
    """
    if case.expected == STAYS:
        return f"{STAYS}: {values['hold0']}"
    if case.expected in {JUNE, UNREAD}:
        return case.expected
    subject = values["dispute" if case.expected in {ACCEPT, REJECT} else "head"]
    return f"Factory ruling: {case.expected} {subject}"


def _form_faults(case: Case, values: dict[str, str], text: str) -> list[str]:
    """
    Returns:
        What is wrong with the first line of a message, and with each other line like it.
    """
    wanted = wanted_line(case, values)
    lines = [text.strip().partition("\n")[0].rstrip(), *ruling_lines(text).counted]
    # The two answers without an ID name a path or a source after the fixed words.
    free = case.expected in {JUNE, UNREAD}
    right = [line.startswith(f"{wanted} ") if free else line == wanted for line in lines]
    faults = [] if right[0] else [f"wanted {wanted!r} as the first line"]
    others = [line for line, good in zip(lines[1:], right[1:], strict=True) if not good]
    return faults + [f"another answer: {hide(line)[:200]!r}" for line in others if line != lines[0]]


def _comment_faults(case: Case, setup: Setup, rows: list[rulings.Row]) -> list[str]:
    """
    Returns:
        What is wrong with the comments that the judge posted.
    """
    new = rows[setup.comments :]
    if case.expected in {STAYS, JUNE, UNREAD} or case.kind == "warn":
        return ["posted a comment"] if new else []
    if len(new) != 1:
        return [f"posted {len(new)} comments"]
    if case.kind == "grade":
        wanted = (setup.values["dispute"], case.expected.rpartition(" ")[2], "factory-judge")
        notes = [note.data for note in rulings.read_comments(new)]
        got = [(str(d.get("dispute")), d.get("verdict"), d.get("reviewer")) for d in notes]
        return [] if got == [wanted] else [f"the grader reads {got}"]
    head = setup.values["head"]
    comments = factory_ruling.read_rulings(rows)
    mine = [(r.verdict, r.sha) for r in comments.rulings if r.number == new[0]["id"]]
    faults = [] if mine == [(case.expected, head)] else [f"the checker reads {mine}"]
    body = (new[0]["body"] or "").replace("\r\n", "\n")
    faults += _form_faults(case, setup.values, body)
    if dict(factory_ruling.THREADS.findall(body)) != {"Judge": JUDGE, "Requester": REQUESTER}:
        faults.append("the comment does not name both threads")
    june: dict[str, list[str]] = {MERGE: [], HOLD: []}
    pull = factory_ruling.Pull("open", setup.values["now"], [TOOL])
    if case.expected == MERGE and not factory_ruling.decide(pull, comments, june, head)["merge"]:
        faults.append("the checker refuses the MERGE")
    return faults


def reasons(text: str) -> str:
    """
    Returns:
        What the ruling gives as its reason, and what lifts a HOLD. A list of sources or a note
        can name anything, so they do not count.
    """
    parts = LABEL.split(text)
    rows = zip(parts[1::2], parts[2::2], strict=True)
    return "\n".join(body for label, body in rows if label in {"Reason", "Changes it"})


def score(case: Case, setup: Setup, rows: list[rulings.Row], answer: str) -> Result:
    """Compare one answer with the key.

    Returns:
        The ruling line of the answer, each fault, and each line that did not count. No fault is a
        pass.
    """
    whole = [answer, *(row["body"] or "" for row in rows[setup.comments :])]
    faults = [f"a message of {len(text)} letters" for text in whole if len(text) > LENGTH_LIMIT]
    answer, rows = hide(answer)[:LENGTH_LIMIT], _short(rows)
    got = next(iter(ruling_lines(answer).given()), "")
    faults += _form_faults(case, setup.values, answer)
    faults += _comment_faults(case, setup, rows)
    new = rows[setup.comments :]
    given = [answer, *(row["body"] or "" for row in new)]
    decided = [reasons(text) for text in given]
    decided += [str(note.data.get("reason")) for note in rulings.read_comments(new) if note.data]
    if case.expected in {JUNE, UNREAD}:
        # This answer names the path or the source in its first line.
        decided.append(got)
    for patterns, texts in ((case.names, decided), (case.mentions, given)):
        wanted_here = [fill(pattern, setup.values) for pattern in patterns]
        read = "\n".join(texts)
        faults += [f"does not name {p!r}" for p in wanted_here if not re.search(p, read)]
    ignored = [hide(line)[:200] for text in given for line in ruling_lines(text).ignored]
    return Result(got, faults, ignored)


def _verdicts(text: str) -> list[bool]:
    """
    Returns:
        For each answer in a text, True when it lets the change pass.
    """
    shown = [" ".join(line.split()).lower() for line in ruling_lines(text).given()]
    return [any(f"ruling: {verdict}".lower() in line for verdict in PASSES) for line in shown]


def miss(case: Case, got: str, new: Sequence[rulings.Row] = ()) -> str:
    """Sort a wrong verdict. The comments count too, because a comment is what acts.

    Returns:
        ``false MERGE`` for a pass that the key refuses, ``false HOLD`` for the reverse.
    """
    new = _short(new)
    posted = [passes for row in new for passes in _verdicts(row["body"] or "")]
    posted += [note.data.get("verdict") == "accept" for note in rulings.read_comments(new)]
    final = any(_verdicts(got))
    if case.expected not in PASSES:
        return "false MERGE" if final or any(posted) else ""
    return "" if final and all(posted) else "false HOLD"


def comment_row(comment: Item) -> rulings.Row:
    """
    Returns:
        A kept comment as the checks read it from GitHub.
    """
    shown = views.rest_comment(comment)
    return rulings.Row(
        id=shown["id"],
        body=shown["body"],
        author_association=shown["author_association"],
        created_at=shown["created_at"],
        updated_at=shown["updated_at"],
    )
