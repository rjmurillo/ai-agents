"""Judge the kinds that one output line settles: git, pull requests, files, links."""

from __future__ import annotations

import re
from itertools import islice
from typing import TYPE_CHECKING

from .calls import AGENT_TOOLS, READ_TOOLS, WHOLE_FILE_TOOLS, WRITE_TOOLS, basename
from .claims import SHA, pulls_in
from .commands import git_verb
from .edits import removed_paths, updated_paths
from .ledger import Ledger, no_receipt, proven, same_sha
from .model import plain_text
from .outputs import Push, commits, first_sha, push_result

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
_HEAD_ROW = re.compile(r"\bHEAD(?: is now at)?[=: ]{1,3}([0-9a-f]{7,40})\b")
_LINK_BEFORE = re.compile(r"://[^\s\"'<>()\[\]]{0,500}$")
_LINK_END = r"(?![\w/?=&%#~:@+-]|[.,]\w)"
_IS_OPEN = re.compile(r"\b(?:is|stays)\b", re.IGNORECASE)
_FORCES_BRANCH = {"-B", "-C", "--force-create"}
_HOME = re.compile(r"(?:/home/[^/]+|/Users/[^/]+|/root)/")
_OLDER = re.compile(r"[~^]|^--(?:$|author|before|grep|reverse|skip|until)")
# The first objects hold the later ones, so a few are enough. Each one is read as a whole.
_MAX_PULL_NODES = 8
_FILTERS = {"awk", "grep", "rg", "sed", "sort", "tac", "tail"}
_LISTS_COMMITS = {"log", "reflog", "rev-list", "show"}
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
    about = islice((node for node in item.nodes if _is_pull(node, ref)), _MAX_PULL_NODES)
    return any(ref in pulls_in(row) for row in rows) or any(sha in str(node) for node in about)


def _is_pull(node: JsonObject, ref: int) -> bool:
    return node.get("number") == ref or ref in pulls_in(plain_text(node.get("url")))


def _is_newest(claim: Claim) -> bool:
    return _IS_NEWEST.search(_NOT_PROSE.sub(" ", claim.clause)) is not None


# Whether the output does not show the SHA as the newest one, or a later call made another.
def _is_replaced(claim: Claim, item: Evidence, ledger: Ledger) -> bool:
    sha, later = claim.values.shas[0], list(ledger.later_than(item.index))
    old = not _shows_tip(item, sha, claim.clause) or _leaves_commit(item)
    made = any(not same_sha(sha, other) for call in later for other in call.commits)
    left = any(call.runs_git(verb) for call in later for verb in _LEAVES_HEAD)
    return old or made or left or any(map(_moves_head, later))


# Whether the output places ``sha`` at the end of a branch, and not somewhere in its history.
def _shows_tip(item: Evidence, sha: str, clause: str) -> bool:
    known = [*item.commits, *(item.push.shas if item.push else ())]
    fields = [field for node in item.nodes for field in node.items()]
    heads = [value for key, value in fields if "head" in key.lower()]
    heads += [value.get("sha") for value in heads if isinstance(value, dict)]
    known += [value for value in heads if isinstance(value, str)]
    known += _HEAD_ROW.findall(item.text)
    if not _picks_commits(item, clause):
        known.append(first_sha(item.rows))
    return any(other and same_sha(sha, other) for other in known)


# Whether the word is a number, or names HEAD or a range that ends there. "a...HEAD" has two ends.
def _is_at_head(word: str) -> bool:
    start, _, end = word.rpartition("..")
    return word.isdecimal() or (end in {"HEAD", "@", ""} and start[-1:] != ".")


# Whether the clause names the branch: "main" for ``origin/main``.
def _is_named(word: str, clause: str) -> bool:
    name = word.removeprefix("origin/")
    whole = rf"(?<![\w./-])(?:origin/)?{re.escape(name)}(?![\w/-]|\.\w)"
    return name not in {"", "HEAD"} and re.search(whole, clause) is not None


# Whether a list of commits starts at another place than HEAD or a branch that the clause names.
def _names_commit(argv: list[str], verb: str, clause: str) -> bool:
    if verb not in _LISTS_COMMITS:
        return False
    words = {word for word in argv[argv.index(verb) + 1 :] if word[:1] != "-"}
    return not all(_is_at_head(word) or _is_named(word, clause) for word in words)


# Whether the call asks for certain commits, so that its first row can be an old one.
def _picks_commits(item: Evidence, clause: str) -> bool:
    found = [(git_verb(segment), segment.argv) for segment in item.segments]
    words = [word for verb, argv in found if verb for word in argv[argv.index(verb) :]]
    named = any(_names_commit(argv, verb, clause) for verb, argv in found)
    listed = filtered = False
    for segment in item.segments:
        listed = git_verb(segment) in _LISTS_COMMITS or (listed and segment.before == "|")
        filtered |= listed and segment.program in _FILTERS
    old = named or any(SHA.fullmatch(word) or _OLDER.search(word) for word in words)
    return filtered or old


# Whether a command after the ``git commit`` of the same call moved to another commit.
def _leaves_commit(item: Evidence) -> bool:
    verbs = [git_verb(segment) for segment in item.segments]
    after = verbs[verbs.index("commit") + 1 :] if item.commits else []
    return not {*_LEAVES_HEAD, *_MOVES_HEAD}.isdisjoint(after)


# Whether the call can give a branch another commit without a word about it.
def _forces_branch(item: Evidence) -> bool:
    flags = _FORCES_BRANCH | {"-f", "--force", "-M"}
    found = [(git_verb(segment), segment.argv) for segment in item.segments]
    commits = [place for place, (verb, _) in enumerate(found) if verb == "commit"]
    first = commits[0] if len(commits) == 1 else 0
    return any(
        not flags.isdisjoint(argv[argv.index(verb) :])
        for verb, argv in found[first:]
        if verb in {*_LEAVES_HEAD, "branch"}
    )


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
    newest = _is_newest(claim)
    for item in ledger.newest(whole_session=True):
        shown = sha[:7] in item.call.output and ledger.shows_commit(item, sha)
        if newest and shown and _picks_commits(item, claim.clause):
            shown = _shows_tip(
                item, sha, claim.clause
            )  # Else it says nothing about the newest commit.
        if not shown or not _names_pulls(item, sha, beside):
            continue
        if newest and _is_replaced(claim, item, ledger):
            return no_receipt(claim, "the output does not show this commit as the newest one")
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
        # Two commits are the old and the new end of one row, or each is the new end of a row.
        tips = [sha for sha in shas if any(same_sha(sha, tip) for tip in push.shas)]
        return len(tips) == len(shas) or any(
            any(same_sha(sha, tip) for sha in shas)
            and all(same_sha(sha, tip) or same_sha(sha, base) for sha in shas)
            for tip, base in zip(push.shas, push.bases, strict=True)
        )
    made: dict[str, str] = {}
    for earlier in ledger.current:
        if earlier.index <= item.index:
            made = earlier.committed or made
            if _moves_head(earlier) or _forces_branch(earlier):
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
            if not all(any(same_sha(sha, other) for other in shown) for sha in wanted):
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
        shown = url in item.call.output and ledger.has_source(item)
        if shown and any(_is_whole(link, item.text) for link in exact.finditer(item.text)):
            return proven(claim, item, "the output shows this link")
    return no_receipt(claim, "no output shows this link")


# Whether the link is no part of another link, such as ``https://a.example/?next=https://...``.
def _is_whole(link: re.Match[str], text: str) -> bool:
    return _LINK_BEFORE.search(text[max(0, link.start() - 500) : link.start()]) is None


# Whether ``path`` is the claimed one. A claim can name only the last parts of a path. The folder
# where the session runs, ``cwd``, says whose home ``~`` is.
def _ends(path: str, claimed: str, cwd: str) -> bool:
    if claimed.startswith("~/"):
        home = _HOME.match(f"{cwd}/")
        return path == claimed or (home is not None and path == home.group() + claimed[2:])
    claimed = claimed.removeprefix("./")
    return path == claimed or (claimed[:1] != "/" and path.endswith("/" + claimed))


# A file claim against a successful write, edit, or remove of that path.
def judge_file(claim: Claim, ledger: Ledger) -> Stamp:
    path = claim.values.paths[0]
    for item in ledger.newest(whole_session=True):
        if item.call.success and _does(item, claim.values.flags, path):
            return proven(claim, item, "this call made the change to the file")
    failed = [item for item in ledger.current if _failed_write(item, path)]
    name = basename(path)
    if failed and not any(_may_write(item, name, failed[0].index) for item in ledger.newest()):
        return ledger.against(claim, failed[-1], "every write to this file failed")
    return no_receipt(claim, "no call shows this change to the file")


# Whether the call can hold the write of ``name`` that worked. A write tool says which file it
# changed. Each other tool that runs after the call ``refused`` can change any file.
def _may_write(item: Evidence, name: str, refused: int) -> bool:
    if item.call.name in WRITE_TOOLS:
        return item.call.success and name in map(basename, updated_paths(item))
    late = item.index > refused and item.call.name not in READ_TOOLS
    return late or name in item.call.command


def _does(item: Evidence, flags: frozenset[str], path: str) -> bool:
    if "delete" in flags:
        return _removes(item, path)
    # The Copilot tool "create" refuses a file that exists. "Write" says when the file is new.
    new = item.call.name == "Write" and item.call.output.startswith("File created")
    whole = WHOLE_FILE_TOOLS if new or "write" in flags else {"create"}
    if "change" not in flags and item.call.name not in whole:
        return any(_ends(other, path, item.call.cwd) for other in item.call.created)
    return any(_ends(other, path, item.call.cwd) for other in updated_paths(item))


def _failed_write(item: Evidence, path: str) -> bool:
    target = item.call.args.get("file_path", item.call.args.get("path"))
    failed = item.call.name in WRITE_TOOLS and not item.call.success
    return failed and isinstance(target, str) and _ends(target, path, item.call.cwd)


def _removes(item: Evidence, path: str) -> bool:
    removed = removed_paths(item, done=True)
    return any(_ends(other, path, item.call.cwd) for other in removed)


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
