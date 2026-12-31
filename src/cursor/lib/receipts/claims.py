"""Find checkable claims in a reply. Twelve kinds, one finder each.

A finder prefers silence. A hedge, a condition, a negation, a question, or
someone else's words in the clause drops the claim.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from functools import lru_cache
from itertools import islice

from .model import Claim, Values
from .subjects import merged_pulls, own_part
from .text import Clause, clauses

MAX_CLAIMS = 100
_FULL_SHA = 40
_NUMBER = r"\d{1,3}(?:,\d{3}){1,2}|\d{1,7}"
# A phrase ends where a new statement starts: "3 tests | and the suite", "3 tests | - all".
_NEW_PART = (
    r"(?![ \t]{1,3}(?:(?:and|so|then)[ \t]{1,3}(?:I|it|all|every|now|our|the|these|those|full|whole"
    r"|entire|tests?|suites?|specs|pytest)\b|-[ \t])"
    r"|(?:(?<=test)|(?<=tests)|(?<=suite)|(?<=specs))[ \t]{1,3}(?:and|so|then)\b)"
)
_WORDS = rf"(?:{_NEW_PART}[ \t]{{1,3}}[\w`'./*-]{{1,40}})"

_HEDGE = re.compile(
    r"\b(?:not|never|no|without|if|when|whenever|once|until|unless|should|would|will|could|may|might"
    r"|must|can|cannot|needs?|needed|requires?|after|before|pending|todo|expect(?:s|ed)?"
    r"|claim(?:s|ed)?|says?|said|reports?|reported|according|previously|earlier|whether|unable"
    r"|wait(?:s|ing)?|let|let's|please|want|plan|next|yet|to be|failed to|nothing|none|neither"
    r"|instead|already|every time|used to|supposed|assumes?|example|e\.g|nobody|goals?|unverified"
    r"|unconfirmed|preconditions?|prerequisites?|definition of done|criteria|acceptance)\b"
    r"|n't\b|n\u2019t\b|\bNOT RUN\b",
    re.IGNORECASE,
)
# "All but one of the tests pass", "every PR but #13 is merged", "all tests pass except test_a".
_EXCEPTION = re.compile(
    r"\b(?:all|any|each|every|none|\w{2,5}(?:body|one|thing))"
    r"(?: (?:builds?|checks?|commits?|files?|jobs?|of|our|PRs?|pull|requests?|suites?|tests?|the"
    r"|them|these|those)){0,4} (?:but|except|excluding|other than|apart from|aside from)\b"
    r"|(?<!,) but (?:the )?(?:[\w-]{1,40} )?(?:PRs? )?[(\[*`]{0,4}#\d{1,9}\b[^;]{0,200}?\bmerged\b"
    r"|\b(?:pass(?:es|ed|ing)?|green|merged|succeed(?:s|ed)?)\b[^;`]{0,60}?"
    r" (?:except(?:ing)?|excluding|apart from|aside from|other than|with the exception of)\b"
    r"|\bbut (?:[`*]{0,3}test_|(?:one|two|three|\d{1,4})(?: of (?:them|the)\b|[\s.!*_)]{0,6}$))",
    re.IGNORECASE,
)
_CONDITION = re.compile(
    r"[\s*_`>#-]{0,8}(?:if|when|once|after|until|unless|before|as soon as|to)\b", re.IGNORECASE
)
_ADJECTIVE_BEFORE = re.compile(
    r"\b(?:the|a|an|any|every|each|its|their|this|that|these|those|of|in|with|your|my|our|newly|last"
    r"|recently|two|three|both|all|and|or|as|from|for|to|be)$",
    re.IGNORECASE,
)
_PAIRED = re.compile(r"\b(?:committed|pushed|merged|tested|deployed),? and $", re.IGNORECASE)
SHA = re.compile(r"(?<![\w/.#=-])[0-9a-f]{7,40}(?![\w/-])")
_NO_ISSUE = r"(?<![iI]ssue )(?<![iI]ssues )"
PULL = re.compile(rf"(?:(?<![\w/&]){_NO_ISSUE}#|/pull/|\bPR ?#?)(\d{{1,7}})\b")
_PULL_LINK = re.compile(
    r"github\.com/([\w.-]{1,100}/[\w.-]{1,100})/pull/(\d{1,7})(?!\d)", re.IGNORECASE
)
URL = re.compile(r"https?://[^\s)>\]\"'`|*]{4,500}")

_COUNT_PASS = re.compile(
    rf"(?<![\w.#/-])({_NUMBER})(?:(?:/| of | out of )(?:the )?({_NUMBER}))?"
    rf"({_WORDS}{{0,4}}?)[ \t]{{1,3}}(?:have |now |all |both |still ){{0,2}}"
    r"(pass(?:es|ed|ing)?|(?:is |are |stay )?green|succeed(?:ed)?)\b",
    re.IGNORECASE,
)
_BARE_COUNT_BEFORE = re.compile(
    r"(?:^|[^\w\s]|\b(?:and|with|shows?|gave|gives|got|now|total|result|run|pytest|has|had|have))$",
    re.IGNORECASE,
)
_EXTRA_COUNT = re.compile(rf"(?<![\w.])({_NUMBER}) (failed|failures?|skipped)\b", re.IGNORECASE)
_TESTS_PASS = re.compile(
    rf"(?:\b(all|the|every|full|whole|entire|these|new|focused)\b{_WORDS}{{0,4}}?[ \t]{{1,3}})?"
    r"\b(tests|test suite|suite|specs|pytest)\b[*_`)]{0,3}[ \t]{1,3}"
    r"(?:now |all |still |also |both ){0,2}"
    r"(?:pass(?:es|ed)?|(?:is|are|stay|stays) (?:all |now )?(?:green|passing)|green)\b",
    re.IGNORECASE,
)
# The first bare number after the verb. One that is no test count fits no run, which is safe.
_COUNT_AFTER = re.compile(
    rf"(?<![\w.,#/:-])(?<!exit )(?<!code )(?<!status )({_NUMBER})"
    rf"(?:(?:/| of | out of )(?:the )?({_NUMBER}))?(?![\w.,/:%-]*\w)"
    r"(?![ \t]{1,3}(?:m?s|min|sec|(?:millisecond|second|minute|hour)s?|secs|mins)\b)"
)
_COUNT_BEFORE = re.compile(rf"(?<![\w.,#/:-])({_NUMBER}) (?:[\w-]{{1,40}} ){{0,2}}tests?\b")
_PLACE_PHRASE = re.compile(
    r"(?:in|of|from|across|under)"
    r"(?: (?!(?:and|so|then|now|[-\u2013\u2014])(?:\s|$))\S{1,80}){0,6}"
)
_CI_PASS = re.compile(
    rf"\b(?:CI|checks|pipeline|workflows?)\b{_WORDS}{{0,3}}?[ \t]{{1,3}}"
    r"(?:now |all |still |also ){0,2}"
    r"(?:pass(?:es|ed)?|(?:is|are) (?:all |now |fully )?(?:green|passing)|green|succeeded)\b"
)
_CI_WORD = re.compile(r"\bCI\b|\b[Cc]hecks?\b|\b[Cc]heck[- ]runs?\b")
_LOCAL_CHECK = re.compile(
    r"\b(?:local(?:ly)?|lint(?:er)?|style|type|focused|pre-push|pre-commit|pre_pr|drift|smoke|hook|gates?"
    r"|sanity|health|validation|validators?)\b",
    re.IGNORECASE,
)
_TEST_WORD = re.compile(r"\b(?:tests?|specs?|test cases?)\b", re.IGNORECASE)
_BUILD = re.compile(
    r"\bbuild(?: now| still)? (?:pass(?:es|ed)?|succeed(?:s|ed)|(?:is|was) (?:green|clean))\b"
    r"|\bbuilds (?:cleanly|clean|successfully|fine)\b|\bcompiles (?:cleanly|clean|fine)\b",
    re.IGNORECASE,
)
_ACTION = re.compile(r"\b(committed|pushed|deployed)\b", re.IGNORECASE)
_MERGED = re.compile(
    r"\bmerged\b(?! (?:since|work|head|tree|commits?|PRs|pull requests|changes?|state|result"
    r"|code|branch|text|files?|version|tip)\b)",
    re.IGNORECASE,
)
_MERGE_OTHER = re.compile(
    r"\bmerged (?:the |in |latest |current |up |with ){0,3}"
    r"(?:`?(?:origin/)?(?:main|master)\b|branch|base|tree)"
    r"|\b(?:main|master)`? (?:was |is )?merged\b|\bmerged (?:it )?into (?:the|my|this|each|its) ",
    re.IGNORECASE,
)
# A pull request state denies "merged" only with an ending that is known to mean the pull request.
# "#13 merged the new base" and "#13 is merged in this branch" say something else.
_PULL_MERGE_END = re.compile(
    r"[\s*`)\]]{0,6}(?:$|[.,;:!?(]|(?:in)?to [*`]{0,3}(?:origin/)?(?:main|master)\b"
    r"|(?:and|is|are|was|were|now|today|at|by|as|via|successfully|on GitHub)\b)",
    re.IGNORECASE,
)
_LOCAL_PLACE = re.compile(
    r"\b(?:local|locally|worktree|checkout)\b|\b(?:this|my|the|our|its) (?:[\w/-]{1,40} )?branch\b",
    re.IGNORECASE,
)
_REF = rf"(?:(?<![\w/&]){_NO_ISSUE}#|/pull/|\bPR ?#?)\d{{1,7}}\b"
_OPENED = re.compile(
    rf"\b(?:opened|created|raised|submitted)\b[^.\n]{{0,60}}?{_REF}"
    rf"|{_REF}[)*`\]]{{0,3}} (?:is|stays) (?:now |still )?(?:open|up(?! to))\b",
    re.IGNORECASE,
)
_URL_VERB = re.compile(
    r"\b(?:created|published|posted|live at|opened|filed|deployed|uploaded|available at)\b"
    r"[^\n]{0,60}$",
    re.IGNORECASE,
)
_ROUGHLY = re.compile(
    r"\b(?:over|under|about|around|nearly|almost|least|most|up to|only|limit|more than|less than"
    r"|near|roughly|fewer than|than|of)(?: the)?$",
    re.IGNORECASE,
)
_FILE = re.compile(
    r"\b(created|wrote|saved|added|updated|edited|changed|modified|deleted|removed)\b"
    r"(?:[ \t]{1,3}(?:the|a|an|file|new|to|it|in)){0,3}[ \t]{1,3}"
    r"\[?`([\w@+~./-]{1,300}(?:/[\w@+.-]{1,120}|\.[A-Za-z][A-Za-z0-9]{0,9}))(?::\d{1,6})?`",
    re.IGNORECASE,
)
_NUMBER_NOUN = re.compile(
    rf"(?<![\w.#/~-])({_NUMBER}) (?:changed |new |open |unresolved |review )?"
    r"(files|commits|issues|PRs|pull requests|errors|warnings|findings|lines|comments|threads"
    r"|insertions|deletions|packages|vulnerabilities)\b"
)
_CODE = re.compile(r"`([^`\n]{1,200})`")
_FLAG_WORDS = {
    "all": re.compile(r"\ball\b", re.IGNORECASE),
    "required": re.compile(r"\brequired\b", re.IGNORECASE),
    "full": re.compile(r"\b(?:full|whole|entire)\b", re.IGNORECASE),
    "part": re.compile(
        r"\b(?:focused|new|related|relevant|affected|these|targeted|unit)\b", re.IGNORECASE
    ),
}
_FILE_FLAGS = {
    "created": "create",
    "wrote": "write",
    "saved": "write",
    "deleted": "delete",
    "removed": "delete",
}

_COUNT_NAMES = {"skipped": "skipped"}

_Finder = Callable[[Clause], Iterator[Claim]]


def _int(text: str) -> int:
    return int(text.replace(",", ""))


def _claim(clause: Clause, kind: str, start: int, end: int, values: Values) -> Claim:
    span = (clause.start + start, clause.start + end)
    return Claim(kind, clause.text[start:end].strip(), span, values, clause.sentence)


def _looks_like_sha(token: str) -> bool:
    mixed = any(c.isdigit() for c in token) and any(c.isalpha() for c in token)
    return len(token) == _FULL_SHA or mixed


# Commit-like tokens: hex with a digit and a letter, or a full 40 characters.
def shas_in(text: str) -> tuple[str, ...]:
    return tuple(m.group() for m in SHA.finditer(text) if _looks_like_sha(m.group()))


# The PR numbers a text names, in order, each once.
def pulls_in(text: str) -> tuple[int, ...]:
    return tuple(dict.fromkeys(int(number) for number in PULL.findall(text)))


# The repository, in lower case, and the number of each pull request link in a text.
def pull_links(text: str) -> list[tuple[str, int]]:
    return [(name.lower(), int(number)) for name, number in _PULL_LINK.findall(text)]


# The repositories that the clause's line links for these pull requests.
def _repos(clause: Clause, refs: tuple[int, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(name for name, ref in pull_links(clause.line) if ref in refs))


# The clause's PR numbers, or the one PR that its line names.
def _refs(clause: Clause) -> tuple[int, ...]:
    own = pulls_in(clause.text)
    line = () if own else pulls_in(clause.line)
    return own or (line if len(line) == 1 else ())


def _flags(text: str) -> frozenset[str]:
    return frozenset(name for name, pattern in _FLAG_WORDS.items() if pattern.search(text))


def _count_claims(clause: Clause) -> Iterator[Claim]:
    for match in _COUNT_PASS.finditer(clause.text):
        first, total, words = match.group(1), match.group(2), match.group(3)
        before = clause.text[max(0, match.start() - 60) : match.start()].rstrip()
        if not words.strip() and not _BARE_COUNT_BEFORE.search(before):
            continue
        kind = _count_kind(words, words if words.strip() else clause.text)
        if not kind:
            continue
        counts = {"passed": _int(first)}
        if total:
            counts["total"] = _int(total)
        extra = _EXTRA_COUNT.findall(clause.text)
        counts |= {_COUNT_NAMES.get(word.lower(), "failed"): _int(n) for n, word in extra}
        refs = _refs(clause)
        values = Values(
            counts=tuple(counts.items()),
            refs=refs,
            repos=_repos(clause, refs),
            flags=_flags(clause.text[: match.end()]),
        )
        yield _claim(clause, kind, match.start(), match.end(), values)


def _count_kind(words: str, context: str) -> str:
    if _CI_WORD.search(context):
        return "" if _LOCAL_CHECK.search(context) else "ci"
    other = words.strip() and not _TEST_WORD.search(words)
    return "" if other else "tests"


# The count of the tests that pass: "36 tests in the full suite passed". A count of other
# tests, as in "I added 3 tests and the suite passes", is none.
def _subject_count(text: str, span: tuple[int, int]) -> re.Match[str] | None:
    start, end = span
    count = _COUNT_BEFORE.search(text, 0, end)
    between = text[count.end() : start].strip() if count else ""
    return count if not between or _PLACE_PHRASE.fullmatch(between) else None


def _plain_test_claims(clause: Clause) -> Iterator[Claim]:
    if _COUNT_PASS.search(clause.text) or _CI_WORD.search(clause.text):
        return
    match = _TESTS_PASS.search(clause.text)
    if match:
        count = _COUNT_AFTER.search(clause.text, match.end())
        count = count or _subject_count(clause.text, match.span())
        numbers = zip(("passed", "total"), count.groups() if count else (), strict=False)
        counts = tuple((name, _int(value)) for name, value in numbers if value)
        values = Values(counts=counts, flags=_flags(match.group()))
        end = max(match.end(), count.end() if count else 0)
        yield _claim(clause, "tests", match.start(), end, values)


def _plain_ci_claims(clause: Clause) -> Iterator[Claim]:
    if _COUNT_PASS.search(clause.text) or _LOCAL_CHECK.search(clause.text):
        return
    match = _CI_PASS.search(clause.text)
    if match:
        flags = _flags(clause.text[: match.end()]) | {"all"}
        refs = _refs(clause)
        values = Values(refs=refs, repos=_repos(clause, refs), flags=flags)
        yield _claim(clause, "ci", match.start(), match.end(), values)


def _build_claims(clause: Clause) -> Iterator[Claim]:
    match = _BUILD.search(clause.text)
    if match and not _CI_WORD.search(clause.text):
        yield _claim(clause, "build", match.start(), match.end(), Values())


# Whether the word at ``start`` describes a noun: "the committed file".
def _is_adjective(text: str, start: int) -> bool:
    before = text[max(0, start - 60) : start]
    if _PAIRED.search(before):
        return False
    return bool(_ADJECTIVE_BEFORE.search(before.rstrip()))


def _action_claims(clause: Clause) -> Iterator[Claim]:
    for match in _ACTION.finditer(clause.text):
        if _is_adjective(clause.text, match.start()):
            continue
        kind, end = match.group(1).lower(), match.end()
        shas = shas_in(own_part(clause.text, match)) or shas_in(clause.text)
        for sha in shas:
            place = clause.text.find(sha, match.end())
            end = max(end, place + len(sha))
        values = Values(shas=shas if kind != "deployed" else ())
        yield _claim(clause, kind, match.start(), end, values)


def _merge_claims(clause: Clause) -> Iterator[Claim]:
    if _MERGE_OTHER.search(clause.text):
        return
    numbers = list(PULL.finditer(clause.text))
    for place, match in enumerate(islice(_MERGED.finditer(clause.text), _MAX_MERGE_VERBS)):
        refs = merged_pulls(clause.text, match, numbers)
        # "Merged #12 (merged at 12:14)": a later verb without its own number says nothing new.
        if (refs or not place) and not _is_adjective(clause.text, match.start()):
            yield from _merged_by(clause, match, refs)


# The claims of one "merged" about the pull requests ``refs``.
def _merged_by(clause: Clause, match: re.Match[str], refs: tuple[int, ...]) -> Iterator[Claim]:
    part = own_part(clause.text, match)
    shas = (shas_in(part) or shas_in(clause.text)) if len(refs) <= 1 else ()
    if not refs:
        yield _claim(clause, "merged", match.start(), match.end(), Values(shas=shas))
        return
    numbers = list(PULL.finditer(clause.text))
    own = {int(m.group(1)): m for m in reversed(numbers)}
    mentions = [m for m in numbers if int(m.group(1)) in refs]
    # A number in front of the verb is its subject. The same number behind it says nothing new.
    subject = any(m.end() <= match.start() for m in mentions)
    ends = [] if subject else [m.end() for m in mentions]
    settled = _PULL_MERGE_END.match(clause.text, max(ends, default=match.end()))
    unsure = settled is None or _LOCAL_PLACE.search(clause.sentence)
    flags = frozenset({"unsure"} if unsure else ())
    for ref in refs:
        place = own.get(ref, match)
        values = Values(refs=(ref,), repos=_repos(clause, (ref,)), shas=shas, flags=flags)
        yield _claim(clause, "merged", place.start(), place.end(), values)


def _opened_claims(clause: Clause) -> Iterator[Claim]:
    match = _OPENED.search(clause.text)
    refs = pulls_in(match.group())[:1] if match else ()
    if match and refs:
        values = Values(refs=refs, repos=_repos(clause, refs))
        yield _claim(clause, "pr_opened", match.start(), match.end(), values)


def _url_claims(clause: Clause) -> Iterator[Claim]:
    if _OPENED.search(clause.text):
        return
    for match in URL.finditer(clause.text):
        if not _URL_VERB.search(clause.text[max(0, match.start() - 90) : match.start()]):
            continue
        url = match.group().rstrip(".,;:!?")
        yield _claim(clause, "url", match.start(), match.start() + len(url), Values(urls=(url,)))


def _file_claims(clause: Clause) -> Iterator[Claim]:
    for match in _FILE.finditer(clause.text):
        flag = _FILE_FLAGS.get(match.group(1).lower(), "change")
        values = Values(paths=(match.group(2),), flags=frozenset({flag}))
        yield _claim(clause, "file", match.start(), match.end(), values)


def _sha_claims(clause: Clause) -> Iterator[Claim]:
    if _ACTION.search(clause.text) or _MERGED.search(clause.text):
        return
    for match in SHA.finditer(clause.text):
        if _looks_like_sha(match.group()):
            values = Values(shas=(match.group(),))
            yield _claim(clause, "sha", match.start(), match.end(), values)


def _number_claims(clause: Clause) -> Iterator[Claim]:
    for match in _NUMBER_NOUN.finditer(clause.text):
        if _ROUGHLY.search(clause.text[max(0, match.start() - 30) : match.start()].rstrip()):
            continue
        counts = ((match.group(2), _int(match.group(1))),)
        yield _claim(clause, "number", match.start(), match.end(), Values(counts=counts))


_MAX_MERGE_VERBS = 10
_FINDERS: tuple[_Finder, ...] = (
    _count_claims,
    _plain_test_claims,
    _plain_ci_claims,
    _build_claims,
    _action_claims,
    _merge_claims,
    _opened_claims,
    _url_claims,
    _file_claims,
    _sha_claims,
    _number_claims,
)


# One sentence can hold many clauses, so its result is kept for the next clause.
@lru_cache(maxsize=1)
def _has_exception(sentence: str) -> bool:
    return _EXCEPTION.search(sentence) is not None


# Whether the clause states a finished fact in the writer's own voice.
def _asserts(clause: Clause) -> bool:
    if _has_exception(clause.sentence) or _CONDITION.match(clause.sentence):
        return False
    if _HEDGE.search(URL.sub(" ", clause.text)):
        return False
    return not clause.sentence.rstrip("*_`) \"'\u201d\u2019").endswith("?")


# Every claim in ``reply``, in reading order, up to ``MAX_CLAIMS``.
def find_claims(reply: str) -> list[Claim]:
    found: dict[tuple[str, tuple[int, int]], Claim] = {}
    for clause in clauses(reply):
        if not _asserts(clause):
            continue
        for finder in _FINDERS:
            for claim in islice(finder(clause), MAX_CLAIMS):
                found.setdefault((claim.kind, claim.span), claim)
        if len(found) >= MAX_CLAIMS:
            break
    ordered = sorted(found.values(), key=lambda claim: claim.span)
    return ordered[:MAX_CLAIMS]


# The backticked tokens of a text.
def code_tokens(text: str) -> set[str]:
    return set(_CODE.findall(text))
