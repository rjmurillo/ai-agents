"""Find the words of a clause that belong to one verb: "#12 is merged | and #13 is open".

A pull request number counts for "merged" only when it is clearly the subject or the object
of that verb. A number with another role gives no number, and so no receipt.
"""

from __future__ import annotations

import re
from typing import NamedTuple

# A verb of another action: "Merged #12 and *opened* #13", "merged #12, which *closes* #34".
_ACTION_TEXT = r"(?<!\bthe )\b(?:closes|fixes|made|refs|resolves|sent|\w{2,30}ed)\b"
_STATE_TEXT = r"\b(?:are|has|have|is|needs?|remains?|stays?|still|was|were)\b"
_OTHER_ACTION = re.compile(_ACTION_TEXT, re.IGNORECASE)
_STATE = re.compile(_STATE_TEXT, re.IGNORECASE)
_NEXT_VERB = re.compile(rf"{_ACTION_TEXT}|{_STATE_TEXT}", re.IGNORECASE)
_JOINT = re.compile(r"[,;] | (?:and|but|while) ")
# The words between two numbers of one list: "#12 (auth), #14 and #15".
_LIST_JOINT = re.compile(
    r"[)\]*`]{0,4}(?: \([^()]{1,80}\))?[\s,&]{0,3}(?:and )?[\[*`]{0,4}(?:\(?https?://\S{1,200})?"
)
_HELPERS = re.compile(
    r"(?:\b(?:all|already|also|are|been|both|finally|got|has|have|is|just|now|squash|successfully"
    r"|then|was|were)[ -]{1,3}){1,6}$",
    re.IGNORECASE,
)
# "#12 is merged" and "#12 has been merged", but not "then merged" or "I have merged".
_PASSIVE = re.compile(r"\b(?:are|been|got|is|was|were)\b", re.IGNORECASE)
_ONE = re.compile(r"\b(?:has|is|was)\b", re.IGNORECASE)

# The known forms around a number. Any other word can give the number another role, as in
# "the parent of #12 is merged", "merged all except #12" and "merged the PR #12 depends on".
_BEFORE_SUBJECT = re.compile(
    r"(?:(?:^|[-.,;:!?|][*_]{0,2} ?"
    r"|\b(?:also|and|(?<=, )but|I confirmed(?: that)?|now(?: that)?|then|while) )"
    r"(?:(?:both|PRs?|pull requests?|the) ){0,2}[\[*`_]{0,4}"
    r"|(?:^|[-.,;:!?|][*_]{0,2} ?)(?:the )?(?:[\w-]{1,40} )?(?:PRs?|pull requests?) \(\[?)"
    r"(?:https?://\S{1,200})?$",
    re.IGNORECASE,
)
_AFTER_SUBJECT = re.compile(
    r"[)\]*`_]{0,4}(?: \([^()]{1,80}\))?(?: in [\w`./-]{1,80})?:? ?", re.IGNORECASE
)
_BEFORE_OBJECT = re.compile(
    r"[)*`_]{0,4}:?[*_]{0,2}"
    r"(?: (?:(?:all|approved|as|both|changes?|final|fix(?:es)?|in|it|last|next|open|PRs?|pull|ready"
    r"|remaining|requests?|the|these|this|via|work) ){0,5}[(\[*`_]{0,4}"
    r"| at \d{1,2}:\d\d(?: [A-Z]{2,4})? \(\[?| (?:an?|the) [\w-]{1,40}(?: [\w-]{1,40})? \(\[?)"
    r"(?:https?://\S{1,200})?",
    re.IGNORECASE,
)
_AFTER_OBJECT = re.compile(
    r"[)\]*`_]{0,4}\s{0,2}(?:$|[-.,;:!?(|/]"
    r"|(?:after|ahead of|and|as|at|before|but|by|into|successfully|to|today|too|via|yesterday)\b)",
    re.IGNORECASE,
)
# "#12 merged cleanly" can tell of a trial merge in a local folder.
_TRIAL = re.compile(r" (?:cleanly|fine|locally|without conflicts?)\b", re.IGNORECASE)
# "The auth work merged *as* #12": the pull request stands behind the verb.
_CARRIED = re.compile(r" (?:as|in|via) (?:PRs? )?[(\[*`_]{0,4}", re.IGNORECASE)
_BESIDE = re.compile(r"[)\]*`_]{0,4} ?")


class _Numbers(NamedTuple):
    """One list of pull request numbers and its place in the clause."""

    refs: list[int]
    start: int
    end: int


# The words around ``verb`` that belong to it, up to the verbs of other actions.
def own_part(text: str, verb: re.Match[str]) -> str:
    return f"{_part_before(text[: verb.start()])} {_part_after(text[verb.end() :])}"


# The words after the last action, and after the last "is" with a joint behind it.
def _part_before(text: str) -> str:
    text = text[max((verb.end() for verb in _OTHER_ACTION.finditer(text)), default=0) :]
    joints = list(_JOINT.finditer(text))
    if not joints:
        return text
    states = [state.end() for state in _STATE.finditer(text) if state.end() <= joints[-1].start()]
    if not states:
        return text
    return text[next(joint.end() for joint in joints if joint.start() >= states[-1]) :]


# The words up to the joint before the next verb, whose subject can stand behind that joint.
def _part_after(text: str) -> str:
    following = _NEXT_VERB.search(text)
    if following:
        text = text[: following.start()]
        joints = list(_JOINT.finditer(text))
        text = text[: joints[-1].start()] if joints else text
    return text.partition(" into ")[0]


# The numbers that "merged" is about. ``numbers`` are the matches of all numbers in ``text``.
def merged_pulls(text: str, verb: re.Match[str], numbers: list[re.Match[str]]) -> tuple[int, ...]:
    before = _lists(text, [number for number in numbers if number.end() <= verb.start()])
    after = _lists(text, [number for number in numbers if number.start() >= verb.end()])
    helpers = _HELPERS.search(text, 0, verb.start())
    passive = helpers is not None and _PASSIVE.search(helpers.group()) is not None
    if after and not (passive and before) and _CARRIED.fullmatch(text, verb.end(), after[0].start):
        return _objects(text, verb, after[0])
    beside = bool(before) and _BESIDE.fullmatch(text, before[-1].end, verb.start()) is not None
    if not after or beside or passive:
        between = beside and after and _BESIDE.fullmatch(text, verb.end(), after[0].start)
        return () if between else _subjects(text, verb, before)
    apart = not before or _JOINT.search(text, before[-1].end, verb.start())
    return _objects(text, verb, after[0]) if apart else ()


# The numbers of ``text``, with the ones that stand in one list together.
def _lists(text: str, numbers: list[re.Match[str]]) -> list[_Numbers]:
    found: list[_Numbers] = []
    for match in numbers:
        ref = int(match.group(1))
        last = found[-1] if found else None
        if last and (ref == last.refs[-1] or _LIST_JOINT.fullmatch(text, last.end, match.start())):
            found[-1] = _Numbers([*last.refs, ref], last.start, match.end())
        else:
            found.append(_Numbers([ref], match.start(), match.end()))
    return found


# "Merged #12 and #14". In "merged #12 and #13 now waits", the last number has its own verb.
def _objects(text: str, verb: re.Match[str], numbers: _Numbers) -> tuple[int, ...]:
    if not _BEFORE_OBJECT.fullmatch(text, verb.end(), numbers.start):
        return ()
    refs = tuple(dict.fromkeys(numbers.refs))
    return refs if _AFTER_OBJECT.match(text, numbers.end) else refs[:-1]


# "#12 is merged", "#12 passed CI and was merged". ``lists`` are the numbers before the verb.
def _subjects(text: str, verb: re.Match[str], lists: list[_Numbers]) -> tuple[int, ...]:
    if not lists or not _BEFORE_SUBJECT.search(text, 0, lists[-1].start):
        return ()
    if _TRIAL.match(text, verb.end()):
        return ()
    between = text[lists[-1].end : verb.start()]
    found = _HELPERS.search(between)
    helpers = found.group() if found else ""
    middle = between.removesuffix(helpers)
    joints = [joint.end() for joint in _JOINT.finditer(middle)]
    joined = bool(helpers) and len(lists) == 1 and joints[-1:] == [len(middle)]
    if not joined and not _AFTER_SUBJECT.fullmatch(middle):
        return ()
    refs = tuple(dict.fromkeys(lists[-1].refs))
    return refs[-1:] if _ONE.search(helpers) else refs
