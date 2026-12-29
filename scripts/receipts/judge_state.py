"""Judge the kinds that one output line settles: git, pull requests, files, links."""

from __future__ import annotations

import re

from . import shell
from .claims import SHA, pulls_in
from .commands import git_verb
from .edits import changed_paths
from .evidence import AGENT_TOOLS, READ_TOOLS, WRITE_TOOLS, Evidence
from .ledger import Ledger, contradicted, no_receipt, proven, same_sha
from .model import Claim, Stamp
from .outputs import Push, push_result

_WORD = re.compile(r"[a-z]{1,40}")
_NOT_PROSE = re.compile(r"`[^`]{0,200}`|https?://\S{1,500}")
_MAX_COUNT_ROW = 120
_IS_OPEN = re.compile(r"\b(?:is|stays)\b")
_QUIET_TOOLS = READ_TOOLS | WRITE_TOOLS | AGENT_TOOLS
_PLAIN_SHA_WORDS = frozenset(
    "a an and are at base branch by commit commits current final for from full head i in is it "
    "latest local main master merge new now of on origin pr pull remote request sha squash "
    "tested the this tip to was".split()
)


def _names_pulls(item: Evidence, refs: tuple[int, ...]) -> bool:
    """Whether the call also shows the pull request that the sentence pairs with the SHA."""
    text = f"{item.call.command}\n{item.call.output}"
    return all(re.search(rf"(?<!\d){ref}(?!\d)", text) for ref in refs)


def _says_more(claim: Claim) -> bool:
    """Whether the sentence says something that a commit line cannot show."""
    text = _NOT_PROSE.sub(" ", SHA.sub(" ", claim.clause))
    return any(word not in _PLAIN_SHA_WORDS for word in _WORD.findall(text.lower()))


def judge_sha(claim: Claim, ledger: Ledger) -> Stamp:
    """A SHA claim: the output must place it as a commit, and the sentence adds nothing."""
    sha = claim.values.shas[0]
    beside = pulls_in(claim.clause.split(sha, 1)[0])[-1:] or pulls_in(claim.clause)[:1]
    for item in ledger.newest(whole_session=True):
        if sha[:7] not in item.call.output or not ledger.shows_commit(item, sha):
            continue
        if _names_pulls(item, beside):
            if _says_more(claim):
                return no_receipt(claim, "the output shows the commit, not what the sentence adds")
            return proven(claim, item, "the output shows this commit")
    return no_receipt(claim, "no output shows this commit")


def judge_committed(claim: Claim, ledger: Ledger) -> Stamp:
    """A commit claim against the line that ``git commit`` prints."""
    shas = claim.values.shas
    for item in ledger.newest(whole_session=bool(shas)):
        if item.commits and all(any(same_sha(sha, c) for c in item.commits) for sha in shas[:1]):
            return proven(claim, item, "git commit printed this commit")
    for item in ledger.newest(whole_session=True) if shas else ():
        if ledger.shows_commit(item, shas[0]):
            return proven(claim, item, "the output shows this commit")
    tried = [item for item in ledger.current if item.runs_git("commit")]
    if tried and not any(item.commits or item.call.success for item in tried):
        return contradicted(claim, tried[-1], "every git commit in this turn failed")
    return no_receipt(claim, "no git commit output shows this")


def judge_pushed(claim: Claim, ledger: Ledger) -> Stamp:
    """A push claim against the ref update that ``git push`` prints."""
    for item in ledger.newest(whole_session=bool(claim.values.shas)):
        push = item.push or _logged_push(item, ledger)
        if push is not None:
            return _judge_push(claim, ledger, item, push)
        if item.commits and ledger.is_current(item):
            return no_receipt(claim, "a commit came after the last push")
    return no_receipt(claim, "no push output in this turn")


def _judge_push(claim: Claim, ledger: Ledger, item: Evidence, push: Push) -> Stamp:
    if push.refused and ledger.is_current(item):
        return contradicted(claim, item, "the remote refused the last push")
    if push.refused or push.current or not push.refs:
        return no_receipt(claim, "the last push moved no ref")
    shas = claim.values.shas
    if shas and not _pushed_sha(shas, push, item, ledger):
        return no_receipt(claim, "the last push does not show this commit")
    return proven(claim, item, "the push output shows the ref update")


def _logged_push(item: Evidence, ledger: Ledger) -> Push | None:
    """The push result in a log that an earlier push wrote."""
    source = ledger.origin(item)
    shown = source is not item and source.runs_git("push")
    return push_result(item.rows) if shown else None


def _pushed_sha(shas: tuple[str, ...], push: Push, item: Evidence, ledger: Ledger) -> bool:
    """Whether the push moved a ref to the SHA, or made the branch of the last commit."""
    if push.shas:
        return any(same_sha(sha, other) for sha in shas for other in push.shas)
    made: dict[str, str] = {}
    for earlier in ledger.current:
        if earlier.index <= item.index:
            made = earlier.committed or made
            if any(map(earlier.runs_git, ("rebase", "reset", "pull", "filter-branch"))):
                made = {}
    last = [sha for branch, sha in made.items() if branch in push.made]
    return any(same_sha(sha, other) for sha in shas for other in last)


def judge_merged(claim: Claim, ledger: Ledger) -> Stamp:
    """A merge claim against the newest state of that pull request."""
    if not claim.values.refs:
        return no_receipt(claim, "the sentence names no pull request")
    ref = claim.values.refs[0]
    mention = re.compile(rf"(?<!\d){ref}(?!\d)")
    mentioned = False
    for item in ledger.newest(whole_session=True):
        states = [state for state in item.pulls if state.number == ref]
        if any(state.state == "MERGED" for state in states):
            shown = [sha for state in states for sha in state.shas]
            wanted = claim.values.shas
            if wanted and not any(same_sha(sha, other) for sha in wanted for other in shown):
                return no_receipt(claim, "the merge output does not show this commit")
            return proven(claim, item, "the output shows this pull request as merged")
        if states:
            if ledger.is_current(item) and not mentioned:
                return contradicted(claim, item, "the newest output shows it as not merged")
            break
        text = f"{item.call.command}\n{item.call.output}"
        mentioned = mentioned or mention.search(text) is not None
    return no_receipt(claim, "no merge output shows this pull request")


def judge_opened(claim: Claim, ledger: Ledger) -> Stamp:
    """An opened-PR claim against create output or an OPEN state."""
    ref = claim.values.refs[0]
    is_open = _IS_OPEN.search(claim.text) is not None
    for item in ledger.newest(whole_session=True):
        if ref in item.opened and (ledger.is_current(item) or not is_open):
            return proven(claim, item, "the create command printed this pull request")
        states = {state.state for state in item.pulls if state.number == ref}
        if is_open and states:
            if states == {"OPEN"}:
                return proven(claim, item, "the output shows this pull request as open")
            break
    return no_receipt(claim, "no output shows that this pull request was opened")


def judge_url(claim: Claim, ledger: Ledger) -> Stamp:
    """A link claim: some tool output in this turn holds exactly this link."""
    url = claim.values.urls[0]
    exact = re.compile(re.escape(url) + r"(?![\w/?=&%-])")
    for item in ledger.newest():
        if item.call.name in _QUIET_TOOLS or not item.call.success:
            continue
        if url in item.call.output and ledger.has_source(item) and exact.search(item.text):
            return proven(claim, item, "the output shows this link")
    return no_receipt(claim, "no output shows this link")


def _ends(path: str, claimed: str) -> bool:
    claimed = claimed.removeprefix("~/").removeprefix("./").lstrip("/")
    return path == claimed or path.endswith("/" + claimed)


def judge_file(claim: Claim, ledger: Ledger) -> Stamp:
    """A file claim against a successful write, edit, or remove of that path."""
    path = claim.values.paths[0]
    for item in ledger.newest(whole_session=True):
        if item.call.success and _does(item, claim.values.flags, path):
            return proven(claim, item, "this call made the change to the file")
    failed = [item for item in ledger.current if _failed_write(item, path)]
    if failed and not ledger.admits_trouble:
        return contradicted(claim, failed[-1], "every write to this file failed")
    return no_receipt(claim, "no call shows this change to the file")


def _does(item: Evidence, flags: frozenset[str], path: str) -> bool:
    if "delete" in flags:
        return _removes(item, path)
    if "create" in flags and item.call.name not in {"Write", "create"}:
        return any(_ends(other, path) for other in item.call.created)
    return any(_ends(other, path) for other in changed_paths(item))


def _failed_write(item: Evidence, path: str) -> bool:
    target = item.call.args.get("file_path", item.call.args.get("path"))
    failed = item.call.name in WRITE_TOOLS and not item.call.success
    return failed and isinstance(target, str) and _ends(target, path)


def _removes(item: Evidence, path: str) -> bool:
    for segment in item.segments:
        if segment.program in {"rm", "trash"} or git_verb(segment) == "rm":
            words = [shell.resolve(word, segment.cwd) or word for word in segment.argv[1:]]
            if any(_ends(word, path) for word in words):
                return True
    return False


def judge_number(claim: Claim, ledger: Ledger) -> Stamp:
    """A count claim: the same number stands next to the same noun in output."""
    noun, number = claim.values.counts[0]
    stem = re.escape(noun.rstrip("s"))
    exact = re.compile(
        rf"(?<![\d.,/-])(?:{number}|{number:,}) (?:\w{{1,20}} )?{stem}s?\b", re.IGNORECASE
    )
    for item in ledger.newest():
        if item.call.name in _QUIET_TOOLS or not ledger.has_source(item):
            continue
        if any(len(row) <= _MAX_COUNT_ROW and exact.search(row) for row in item.rows):
            return proven(claim, item, "the output shows this count")
    return no_receipt(claim, "no output shows this count")
