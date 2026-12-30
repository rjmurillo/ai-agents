"""Judge the kinds that one output line settles: git, pull requests, files, links."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .calls import AGENT_TOOLS, READ_TOOLS, WHOLE_FILE_TOOLS, WRITE_TOOLS
from .claims import SHA, pulls_in
from .commands import git_verb
from .edits import removed_paths, updated_paths
from .ledger import Ledger, no_receipt, proven, same_sha
from .outputs import Push, commits, push_result

if TYPE_CHECKING:
    from .facts import Evidence
    from .model import Claim, JsonObject, Stamp

_WORD = re.compile(r"[a-z]{1,40}")
_NOT_PROSE = re.compile(r"`[^`]{0,200}`|https?://\S{1,500}")
_MAX_COUNT_ROW = 120
_IS_NEWEST = re.compile(r"\b(?:latest|newest|current|head|tip|now)\b", re.IGNORECASE)
_MOVES_HEAD = ("rebase", "reset", "pull", "filter-branch", "cherry-pick", "revert", "am", "merge")
_LEAVES_HEAD = ("checkout", "switch")
_HAD_NOTHING = re.compile(r"\bnothing (?:added )?to commit\b|\bno changes added\b")
_LINK_END = r"(?![\w/?=&%#~:@+-]|[.,]\w)"
_IS_OPEN = re.compile(r"\b(?:is|stays)\b")
_QUIET_TOOLS = READ_TOOLS | WRITE_TOOLS | AGENT_TOOLS
_PLAIN_SHA_WORD = re.compile(
    r"a|an|and|are|at|base|branch|by|commits?|current|final|for|from|full|head|i|in|is|it|latest"
    r"|local|main|master|merge|new|now|of|on|origin|pr|pull|remote|request|sha|squash|tested|the"
    r"|this|tip|to|was"
)


# Whether the call is about the pull request that the sentence pairs with the SHA, or shows
# both in one row or one JSON object.
def _names_pulls(item: Evidence, sha: str, refs: tuple[int, ...]) -> bool:
    return all(ref == item.named_pull or _is_beside(item, sha[:7], ref) for ref in refs)


def _is_beside(item: Evidence, sha: str, ref: int) -> bool:
    rows = [row for row in item.rows if sha in row and not row.startswith(("{", "["))]
    return any(ref in pulls_in(row) for row in rows) or any(
        _is_pull(node, ref) and sha in str(node) for node in item.nodes
    )


def _is_pull(node: JsonObject, ref: int) -> bool:
    return node.get("number") == ref or ref in pulls_in(str(node.get("url", "")))


# Whether the sentence calls the SHA the newest one, and a later call made another.
def _is_replaced(claim: Claim, item: Evidence, ledger: Ledger) -> bool:
    if _IS_NEWEST.search(_NOT_PROSE.sub(" ", claim.clause)) is None:
        return False
    sha, later = claim.values.shas[0], list(ledger.later_than(item.index))
    made = any(not same_sha(sha, other) for call in later for other in call.commits)
    left = any(call.runs_git(verb) for call in later for verb in _LEAVES_HEAD)
    return made or left or any(map(_moves_head, later))


# Whether a git command of this call can point the branch at a commit that it does not print.
def _moves_head(item: Evidence) -> bool:
    quiet_commit = item.runs_git("commit") and not item.commits
    return quiet_commit or any(map(item.runs_git, _MOVES_HEAD))


# Whether the sentence says something that a commit line cannot show.
def _says_more(claim: Claim) -> bool:
    text = _NOT_PROSE.sub(" ", SHA.sub(" ", claim.clause))
    return not all(map(_PLAIN_SHA_WORD.fullmatch, _WORD.findall(text.lower())))


# A SHA claim: the output must place it as a commit, and the sentence adds nothing.
def judge_sha(claim: Claim, ledger: Ledger) -> Stamp:
    sha = claim.values.shas[0]
    beside = pulls_in(claim.clause.split(sha, 1)[0])[-1:] or pulls_in(claim.clause)[:1]
    for item in ledger.newest(whole_session=True):
        shown = sha[:7] in item.call.output and ledger.shows_commit(item, sha)
        if not shown or not _names_pulls(item, sha, beside):
            continue
        if _is_replaced(claim, item, ledger):
            return no_receipt(claim, "a later command made another commit")
        if _says_more(claim):
            return no_receipt(claim, "the output shows the commit, not what the sentence adds")
        return proven(claim, item, "the output shows this commit")
    return no_receipt(claim, "no output shows this commit")


# A commit claim against the line that ``git commit`` prints.
def judge_committed(claim: Claim, ledger: Ledger) -> Stamp:
    if claim.values.shas:
        shown = [_shows_committed(sha, ledger) for sha in claim.values.shas]
        found = [item for item in shown if item is not None]
        if len(found) == len(shown):
            newest = max(found, key=lambda item: item.index)
            return proven(claim, newest, "the output shows this commit")
    else:
        for item in ledger.newest():
            if item.commits:
                return proven(claim, item, "git commit printed this commit")
    tried = [item for item in ledger.current if item.runs_git("commit")]
    if tried and all(map(_commit_failed, tried)):
        return ledger.against(claim, tried[-1], "every git commit in this turn failed")
    return no_receipt(claim, "no git commit output shows this")


# Whether the failure of this call must be the failure of its ``git commit``.
def _commit_failed(item: Evidence) -> bool:
    # A row beside an older file proves no commit, but it speaks against a failure too.
    if item.call.success or commits(item.rows):
        return False
    # With nothing to commit, an earlier commit can already hold the change. A call without
    # output can be a guard that found a clean tree.
    if not item.text.strip() or _HAD_NOTHING.search(item.text):
        return False
    # A command after a quiet commit can be the one that failed.
    verbs = [git_verb(segment) for segment in item.segments]
    return verbs.index("commit") == len(verbs) - 1


# The newest call that made the commit, or else one that shows it.
def _shows_committed(sha: str, ledger: Ledger) -> Evidence | None:
    items = list(ledger.newest(whole_session=True))
    made = (item for item in items if any(same_sha(sha, commit) for commit in item.commits))
    shown = (item for item in items if ledger.shows_commit(item, sha))
    return next(made, None) or next(shown, None)


# A push claim against the ref update that ``git push`` prints.
def judge_pushed(claim: Claim, ledger: Ledger) -> Stamp:
    for item in ledger.newest(whole_session=bool(claim.values.shas)):
        push = item.push or _logged_push(item, ledger)
        if push is not None:
            return _judge_push(claim, ledger, item, push)
        if item.runs_git("push") and not claim.values.shas:
            return no_receipt(claim, "the last push shows no result")
        if item.commits and ledger.is_current(item):
            return no_receipt(claim, "a commit came after the last push")
    return no_receipt(claim, "no push output in this turn")


def _judge_push(claim: Claim, ledger: Ledger, item: Evidence, push: Push) -> Stamp:
    # A refused ref beside a moved one can be a retry or another branch.
    refused = push.refused and not (push.refs or push.current)
    if refused and ledger.is_current(item) and not claim.values.shas:
        return ledger.against(claim, item, "the remote refused the last push")
    if push.refused or push.current or not push.refs:
        return no_receipt(claim, "the last push moved no ref")
    shas = claim.values.shas
    if shas and not _pushed_sha(shas, push, item, ledger):
        return no_receipt(claim, "the last push does not show this commit")
    return proven(claim, item, "the push output shows the ref update")


# The push result in a log that an earlier push wrote.
def _logged_push(item: Evidence, ledger: Ledger) -> Push | None:
    source = ledger.origin(item)
    shown = source is not item and source.runs_git("push") and item.one_source
    return push_result(item.rows) if shown else None


# Whether the push moved a ref to the one SHA, or from the first to the second, or made the
# branch of the last commit.
def _pushed_sha(shas: tuple[str, ...], push: Push, item: Evidence, ledger: Ledger) -> bool:
    if push.shas:
        tip = any(same_sha(sha, other) for sha in shas for other in push.shas)
        ends = (*push.shas, *push.bases)
        return tip and all(any(same_sha(sha, other) for other in ends) for sha in shas)
    made: dict[str, str] = {}
    for earlier in ledger.current:
        if earlier.index <= item.index:
            made = earlier.committed or made
            if _moves_head(earlier):
                made = {}
    last = [sha for branch, sha in made.items() if branch in push.made]
    return all(any(same_sha(sha, other) for other in last) for sha in shas)


# Whether the call can bring the commits of an open pull request into a local branch.
def _merges_locally(item: Evidence) -> bool:
    return any(map(item.runs_git, ("merge", "pull", "rebase", "cherry-pick")))


# A merge claim against the newest state of that pull request.
def judge_merged(claim: Claim, ledger: Ledger) -> Stamp:
    if not claim.values.refs:
        return no_receipt(claim, "the sentence names no pull request")
    ref = claim.values.refs[0]
    mention = re.compile(rf"(?<!\d){ref}(?!\d)")
    mentioned = False
    for item in ledger.newest(whole_session=True):
        states = [s for s in item.pulls if s.number == ref and s.state != "ENDED"]
        if any(state.state == "MERGED" for state in states):
            shown = [sha for state in states for sha in state.shas]
            wanted = claim.values.shas
            if wanted and not any(same_sha(sha, other) for sha in wanted for other in shown):
                return no_receipt(claim, "the merge output does not show this commit")
            return proven(claim, item, "the output shows this pull request as merged")
        if states and ledger.is_current(item) and not mentioned:
            if "unsure" in claim.values.flags or any(map(_merges_locally, ledger.all)):
                return no_receipt(claim, "the sentence can be about another merge")
            return ledger.against(claim, item, "the newest output shows it as not merged")
        if states or item.doubts(ref, "MERGED"):
            break
        text = f"{item.call.command}\n{item.call.output}"
        mentioned = mentioned or mention.search(text) is not None or item.doubts(ref, "OPEN")
    return no_receipt(claim, "no merge output shows this pull request")


# An opened-PR claim against create output or an OPEN state.
def judge_opened(claim: Claim, ledger: Ledger) -> Stamp:
    ref = claim.values.refs[0]
    is_open = _IS_OPEN.search(claim.text) is not None
    for item in ledger.newest(whole_session=True):
        if ref in item.opened and (ledger.is_current(item) or not is_open):
            return proven(claim, item, "the create command printed this pull request")
        states = {state.state for state in item.pulls if state.number == ref}
        if is_open and states == {"OPEN"}:
            return proven(claim, item, "the output shows this pull request as open")
        if is_open and (states or item.doubts(ref, "OPEN")):
            break
    return no_receipt(claim, "no output shows that this pull request was opened")


# A link claim: some tool output in this turn holds exactly this link.
def judge_url(claim: Claim, ledger: Ledger) -> Stamp:
    url = claim.values.urls[0]
    exact = re.compile(re.escape(url) + _LINK_END)
    for item in ledger.newest():
        if item.call.name in _QUIET_TOOLS or not item.call.success:
            continue
        if url in item.call.output and ledger.has_source(item) and exact.search(item.text):
            return proven(claim, item, "the output shows this link")
    return no_receipt(claim, "no output shows this link")


def _ends(path: str, claimed: str) -> bool:
    claimed = claimed.removeprefix("~/").removeprefix("./").lstrip("/")
    return path == claimed or path.endswith("/" + claimed)


# A file claim against a successful write, edit, or remove of that path.
def judge_file(claim: Claim, ledger: Ledger) -> Stamp:
    path = claim.values.paths[0]
    for item in ledger.newest(whole_session=True):
        if item.call.success and _does(item, claim.values.flags, path):
            return proven(claim, item, "this call made the change to the file")
    failed = [item for item in ledger.current if _failed_write(item, path)]
    if failed:
        return ledger.against(claim, failed[-1], "every write to this file failed")
    return no_receipt(claim, "no call shows this change to the file")


def _does(item: Evidence, flags: frozenset[str], path: str) -> bool:
    if "delete" in flags:
        return _removes(item, path)
    if "create" in flags and item.call.name not in WHOLE_FILE_TOOLS:
        return any(_ends(other, path) for other in item.call.created)
    return any(_ends(other, path) for other in updated_paths(item))


def _failed_write(item: Evidence, path: str) -> bool:
    target = item.call.args.get("file_path", item.call.args.get("path"))
    failed = item.call.name in WRITE_TOOLS and not item.call.success
    return failed and isinstance(target, str) and _ends(target, path)


def _removes(item: Evidence, path: str) -> bool:
    return any(_ends(removed, path) for removed in removed_paths(item))


# A count claim: the same number stands next to the same noun in output.
def judge_number(claim: Claim, ledger: Ledger) -> Stamp:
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
