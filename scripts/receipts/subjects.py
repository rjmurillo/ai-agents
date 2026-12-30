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
# What can follow a list. Any other word can be the verb of its last number.
_LIST_END = re.compile(
    r"[)\]*`]{0,4}\s{0,2}(?:$|[.,;:!?(]"
    r"|(?:after|and|as|at|before|but|by|for|from|in|into|on|to|today|too|via|with)\b)",
    re.IGNORECASE,
)
_HELPERS = re.compile(
    r"(?:\b(?:all|already|also|are|been|both|finally|got|has|have|is|just|now|squash|successfully|then|was"
    r"|were)[ -]{1,3}){1,6}$",
    re.IGNORECASE,
)
# "#12 is merged" and "#12 has been merged", but not "then merged" or "I have merged".
_PASSIVE = re.compile(r"\b(?:are|been|got|is|was|were)\b", re.IGNORECASE)
# "The revert *of* #12", "the fix *that* unblocks #12": the number names something else.
_OF_OTHER = re.compile(
    r"\b(?:after|behind|by|for|from|into|of|on|to|with)(?: the)?(?: pull requests?)?[ (\[*`]{1,4}$"
    r"|\bthat\b",
    re.IGNORECASE,
)
# "#12 merged", "**#12** merged": nothing stands between the number and the verb.
_BESIDE = re.compile(r"[)\]*`_]{0,4} ?")
# "The auth work merged *as* #12": the pull request stands behind the verb.
_CARRIED = re.compile(r" (?:as|in|via) (?:PRs? )?[(\[*`]{0,4}", re.IGNORECASE)
_ONE = re.compile(r"\b(?:has|is|was)\b", re.IGNORECASE)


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
    beside = before and _BESIDE.fullmatch(text, before[-1].end, verb.start())
    if after and _CARRIED.fullmatch(text, verb.end(), after[0].start):
        found = after[0].refs
    elif after and not beside and not (helpers and _PASSIVE.search(helpers.group())):
        apart = not before or _JOINT.search(text, before[-1].end, verb.start())
        found = _objects(text, verb, after[0]) if apart else []
    else:
        found = _subjects(text, verb, before)
    return tuple(dict.fromkeys(found))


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
def _objects(text: str, verb: re.Match[str], numbers: _Numbers) -> list[int]:
    between = text[verb.end() : numbers.start]
    if _JOINT.search(between) or _NEXT_VERB.search(between) or _OF_OTHER.search(between):
        return []
    several = len(set(numbers.refs)) > 1
    ends = not several or _LIST_END.match(text, numbers.end) is not None
    return numbers.refs if ends else numbers.refs[:-1]


# "#12 is merged", "#12 passed CI and was merged". ``lists`` are the numbers before the verb.
def _subjects(text: str, verb: re.Match[str], lists: list[_Numbers]) -> list[int]:
    if not lists or _OF_OTHER.search(text, 0, lists[-1].start):
        return []
    numbers = lists[-1]
    between = text[numbers.end : verb.start()]
    found = _HELPERS.search(between)
    helpers = found.group() if found else ""
    middle = between.removesuffix(helpers)
    joints = list(_JOINT.finditer(middle))
    if joints:
        clear = bool(helpers) and joints[-1].end() == len(middle) and len(lists) == 1
    else:
        apart = len(lists) == 1 or _JOINT.search(text, lists[-2].end, numbers.start)
        beside = _BESIDE.fullmatch(middle)
        clear = bool(beside or (apart and not _NEXT_VERB.search(middle)))
    if not clear:
        return []
    return numbers.refs[-1:] if _ONE.search(helpers) else numbers.refs
