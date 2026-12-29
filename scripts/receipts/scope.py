"""Compare what a claim names with its evidence: a repository, a target, a test, a check.

A claim can hold more than a verb and a number. "Pushed to `origin`" says where, and "the
integration checks pass" says which. Evidence for another place proves nothing about it.
"""

from __future__ import annotations

import re
from itertools import pairwise
from typing import TYPE_CHECKING

from .claims import SHA, code_tokens, pull_links
from .commands import git_verb
from .ledger import Ledger, no_receipt

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .evidence import Evidence
    from .model import Claim, Stamp
    from .outputs import CheckRow
    from .shell import Segment

_NAME = r"[\w.-]{1,100}"
_REMOTE = re.compile(rf"github\.com[/:]({_NAME}/{_NAME}?)(?:\.git)?(?=[\s/)\"']|$)", re.IGNORECASE)
_API_PATH = re.compile(rf"\brepos/({_NAME}/{_NAME})(?:/|$)")
_REPO_SETTING = re.compile(rf"\bGH_REPO=[\"']?(?:{_NAME}/)?({_NAME}/{_NAME})")
_REPO_FLAGS = {"--repo", "-R", "-Repo"}
_OWNER_FLAGS = {"--owner", "-Owner"}
_REMOTE_VERBS = ("push", "remote", "fetch", "pull", "clone")

_TARGET = re.compile(
    r"\b(?:to|into|onto)[ \t]{1,3}(?:(?:the|its|our|my|a) )?[`*_\[]{0,3}(\w[\w./@-]{0,200})"
)
_OBJECT = re.compile(
    r"\b(?:committed|pushed|deployed) (?:the )?(?:branch )?`([^`]{1,200})`", re.IGNORECASE
)
_PART_END = re.compile(r",[ \t]| and | then |; ")
_PLAIN_TARGETS = {"branch", "github", "it", "pr", "pull", "remote", "same", "this"}
_PLACED_KINDS = {"committed", "deployed", "merged", "pushed"}
_MAIN = {"main", "master"}

_NOT_WORDS = re.compile(r"`[^`]{0,200}`|https?://\S{1,500}|#\d{1,7}")
_NEAR = re.compile(r"([A-Za-z][\w-]{0,60})[ \t]$")
_WORD = re.compile(r"[A-Za-z][\w-]{0,60}")
_PLAIN_TEXT = """
    a all also and are both confirmed current every final for four full fully green head in is it
    its latest local main my new now of on our out pass passed passes passing pr pull remaining
    remote request required so stay stays still succeed succeeded succeeds that the their then
    these those three to two which whole with
"""
_CHECK_TEXT = "actions check checks ci github pipeline run runs workflow workflows"
_TEST_TEXT = """
    added affected automated complete entire existing focused have project pytest python
    regression related relevant repo repository same spec specs suite suites targeted test tests
    unit updated
"""
_PLAIN_CHECKS = {*_PLAIN_TEXT.split(), *_CHECK_TEXT.split()}
_PLAIN_TESTS = {*_PLAIN_TEXT.split(), *_TEST_TEXT.split()}
_SCOPE_FLAGS = {"-k", "-m", "-t", "--deselect", "--ignore", "--filter"}


# The stamp, or no receipt when its call is about another repository or target.
def within_scope(stamp: Stamp, ledger: Ledger) -> Stamp:
    number = stamp.receipt.number if stamp.receipt else 0
    cited = next((item for item in ledger.all if item.receipt.number == number), None)
    if cited is None:
        return stamp
    if stamp.claim.values.repos and not _same_repository(stamp.claim, cited, ledger):
        return no_receipt(stamp.claim, "the output does not show this repository")
    if stamp.claim.kind in _PLACED_KINDS and not _same_target(stamp.claim, cited):
        return no_receipt(stamp.claim, "the output does not show the target in this sentence")
    return stamp


# The repositories that the arguments of a call name, in lower case.
def _named_repositories(item: Evidence) -> set[str]:
    found = set(_REPO_SETTING.findall(item.call.command))
    owner, name = item.call.args.get("owner"), item.call.args.get("repo")
    if isinstance(name, str):
        found.add(f"{owner}/{name}" if isinstance(owner, str) else name)
    for segment in item.segments:
        found |= _repository_words(segment)
    return {repository.lower() for repository in found}


def _repository_words(segment: Segment) -> set[str]:
    words = [part for word in segment.argv for part in _split_flag(word)]
    owner = next((value for flag, value in pairwise(words) if flag in _OWNER_FLAGS), "")
    named = [value for flag, value in pairwise(words) if flag in _REPO_FLAGS]
    found = {"/".join([owner, *value.split("/")][-2:]).lstrip("/") for value in named}
    if segment.program == "gh":
        text = " ".join(segment.argv)
        found |= {*_API_PATH.findall(text), *(repository for repository, _ in pull_links(text))}
    return found


def _split_flag(word: str) -> list[str]:
    flag, equals, value = word.partition("=")
    return [flag, value] if equals and flag in _REPO_FLAGS | _OWNER_FLAGS else [word]


# Whether the evidence is about the repository that the claim links.
def _same_repository(claim: Claim, item: Evidence, ledger: Ledger) -> bool:
    wanted = set(claim.values.repos)
    linked = {repository for repository, ref in pull_links(item.text) if ref in claim.values.refs}
    shown = _named_repositories(item) or linked or _home_repositories(ledger)
    return len(wanted) == 1 and shown == wanted


# The repositories that git talked to without a repository in the command.
def _home_repositories(ledger: Ledger) -> set[str]:
    found: set[str] = set()
    for item in ledger.newest(whole_session=True):
        if any(map(item.runs_git, _REMOTE_VERBS)):
            found.update(_REMOTE.findall(item.text))
        elif item.opened and not _named_repositories(item):
            found.update(repository for repository, _ in pull_links(item.text))
    return {repository.lower() for repository in found}


# Whether the evidence shows the branch, remote or place that the claim names.
def _same_target(claim: Claim, item: Evidence) -> bool:
    after = claim.clause.partition(claim.text)[2]
    part = _PART_END.split(claim.text + after)[0]
    targets = [*_TARGET.findall(part)[:1], *_OBJECT.findall(part)[:1]]
    names = [target.rstrip(".`*_") for target in targets]
    return all(_shows_target(claim.kind, name, item) for name in names if _is_place(name))


# Whether the word names one place. "The remote", a commit and a PR number do not.
def _is_place(word: str) -> bool:
    return not (word.lower() in _PLAIN_TARGETS or SHA.fullmatch(word) or word.isdecimal())


def _shows_target(kind: str, target: str, item: Evidence) -> bool:
    if kind == "merged" and target in _MAIN:
        bases = {node.get("baseRefName", node.get("base")) for node in item.nodes}
        return not {base for base in bases if isinstance(base, str)} - {target}
    if kind == "pushed":
        pushes = [segment.argv for segment in item.segments if git_verb(segment) == "push"]
        words = " ".join(word for argv in pushes for word in argv)
        if pushes and not any(map(_names_remote, pushes)):
            words = f"{words} origin"
    else:
        words = item.call.command
    named = re.compile(rf"(?<![\w.-]){re.escape(target.removeprefix('origin/'))}(?![\w-])")
    return named.search(f"{words}\n{item.text}") is not None


# Whether a ``git push`` says where it pushes. Without a remote, git takes the default one.
def _names_remote(argv: list[str]) -> bool:
    return any(not word.startswith("-") for word in argv[argv.index("push") + 1 :])


# The words of a claim that say which tests or checks it means, and its backticked names.
def _qualifiers(claim: Claim, plain: set[str]) -> set[str]:
    near = None if claim.values.counts else _NEAR.search(claim.clause.partition(claim.text)[0])
    text = _NOT_WORDS.sub(" ", f"{near.group(1) if near else ''} {claim.text}")
    words = {word for word in _WORD.findall(text) if word.lower() not in plain}
    return words | code_tokens(claim.text)


# The rows that a check claim is about, or nothing when the list misses a named check.
def claimed_rows(claim: Claim, rows: list[CheckRow]) -> list[CheckRow]:
    named = _qualifiers(claim, _PLAIN_CHECKS)
    matches = {name: [row for row in rows if name.lower() in row.name.lower()] for name in named}
    if not all(matches.values()):
        return []
    known = {row.name for row in rows}
    exact = code_tokens(claim.clause) & known
    chosen = exact | {row.name for found in matches.values() for row in found}
    return [row for row in rows if row.name in chosen] if chosen else rows


# Whether a run covers every test, file or area that the claim names.
def covers_tests(claim: Claim, segments: Iterable[Segment], *, whole: bool) -> bool:
    argvs = [segment.argv for segment in segments]
    tokens = [token for token in code_tokens(claim.clause) if _names_test(token)]
    named = all(any(_selects(argv, token) for argv in argvs) for token in tokens)
    words = " ".join(word for argv in argvs for word in argv).lower()
    areas = _qualifiers(claim, _PLAIN_TESTS) - code_tokens(claim.text)
    return named and (whole or all(area.lower().rstrip("s") in words for area in areas))


_TOKEN = re.compile(r"[\w./:\[\]-]{1,400}")


def _names_test(word: str) -> bool:
    return word != "pytest" and "test" in word and _TOKEN.fullmatch(word) is not None


# Whether the arguments select the test or the whole file that ``name`` names.
def _selects(argv: list[str], name: str) -> bool:
    exact = any(word == "-k" and value == name for word, value in pairwise(argv))
    cut = any(word.partition("=")[0] in _SCOPE_FLAGS for word in argv)
    file, _, _ = name.partition("::")
    wanted = {name, file} if "::" in name else {name}
    ends = (*(f"/{word}" for word in wanted), f"::{name}")
    return exact or (not cut and any(word in wanted or word.endswith(ends) for word in argv))


# Whether a check script says that its list misses a check run that it waits for.
def misses_checks(claim: Claim, item: Evidence) -> bool:
    keys = ("MissingRequiredChecks", "ChecksIncomplete")
    states = {node.get("RequiredState", "SUCCESS") for node in item.nodes}
    unsure = "required" in claim.values.flags and states - {"SUCCESS"}
    return bool(unsure) or any(node.get(key) for node in item.nodes for key in keys)
