"""Compare what a claim names with its evidence: a repository, a target, a test, a check.

A claim can hold more than a verb and a number. "Pushed to `origin`" says where, and "the
integration checks pass" says which. Evidence for another place proves nothing about it.
"""

from __future__ import annotations

import re
from itertools import pairwise, takewhile
from typing import TYPE_CHECKING

from . import outputs
from .calls import basename
from .claims import SHA, code_tokens, pull_links
from .commands import git_verb, git_words
from .ledger import Ledger, no_receipt, same_sha
from .model import plain_text
from .shell import git_folder

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .facts import Evidence
    from .model import Claim, JsonObject, Stamp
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
_WHERE = re.compile(
    r"[ \t*_)]{0,4}(?:on|for|in|at|against)[ \t]{1,3}(?:(?:the|its|our|my|this) )?[`*_\[]{0,3}"
    r"([\w#][\w./:@#-]{0,300})"
)
_PLAIN_PATH = re.compile(r"(?<![\w./:-])[\w-]{1,80}(?:/[\w-]{1,80}){1,5}(?![\w/])")
_PART_END = re.compile(r",[ \t]| and | then |; |\. ")
_TEST_FOLDERS = {"e2e", "integration", "test", "tests"}
_PLACE_TEXT = """
    branch ci commit full github head it less new pipeline pr project pull python remote repo
    repository same suite this total under worktree
"""
_PLAIN_TARGETS = set(_PLACE_TEXT.split())
_PLACED_KINDS = {"committed", "deployed", "merged", "pushed"}
_MAIN = {"main", "master"}

_NOT_WORDS = re.compile(r"`[^`]{0,200}`|https?://\S{1,500}|#\d{1,7}")
_JOINT = re.compile(r"(,? (?:and|or) |, | [-\u2013\u2014] |:[*_]{0,3} |; )")
_LIST_JOINT = re.compile(r",? (?:and|or) ")
# A count without a subject takes the label before it: "Integration tests: 42 passed" and
# "Integration tests pass (42 passed)" name the tests first.
_BARE_COUNT = re.compile(
    r"[\d,]{1,12}(?:(?:/| of | out of )[\d,]{1,12})? (?:tests? )?"
    r"(?:pass(?:es|ed|ing)?|succeeded|green)\b",
    re.IGNORECASE,
)
_LABEL_END = re.compile(r"(:[*_]{0,3}| [-\u2013\u2014]|,) $| \($")
_LABEL_NOUN = re.compile(r"(\S{1,80} )?(?:tests?|specs?|suites?|checks?)$", re.IGNORECASE)
_LABEL_VERB = re.compile(
    r"[ \t](?:(?:all|now|are|is) ){0,2}(?:pass(?:es|ed|ing)?|green)$", re.IGNORECASE
)
# "On `main`": no test run shows which branch it ran on.
_ON_BRANCH = re.compile(
    r"\b(?:on|against) (?:the )?(?:`[^`\n]{1,200}`|[*_]{0,3}(?:main|master)\b)", re.IGNORECASE
)
_REFSPEC = re.compile(r"\+?[\w./-]{0,200}:([\w./-]{1,200})")
# An option of ``git push`` that takes the next word as its value, also in its short forms.
_PUSH_VALUE = re.compile(r"-[a-z0-9]{0,20}o|--(?:pu|re|e)[a-z-]{0,30}")
_MOVED_REF = re.compile(r"\S{1,200} {1,8}-> {1,4}")
_ASIDE = re.compile(r" \([^()]{0,200}\)")
# "I repaired `unit`" is a statement of its own. "The `unit`" and "Billing" are names.
_STATEMENT = re.compile(
    r"\b(?:I|we|you|it|they|is|are|was|were|has|have|had|ran|re-ran|reran|made|wrote|built|done"
    r"|works?|pass(?:es)?|\w{2,30}ed)\b",
    re.IGNORECASE,
)
_WHOLE = re.compile(r"\b(?:all|every|full|whole|entire)\b", re.IGNORECASE)
_MAX_NAME_WORDS = 4
_MAX_LABEL_WORDS = 2
_WORD = re.compile(r"[A-Za-z][\w-]{0,60}")
_PART = re.compile(r"[a-z0-9]{1,60}")
_PLAIN_TEXT = """
    a all also and are both but confirmed currently every final finally for full fully green in is
    it its last latest local locally my now of on our out pass passed passes passing pr pull remote
    request required so stay stays still succeed succeeded succeeds that the their then these those
    to whole
"""
_REPORT_TEXT = """
    evidence output proof result results run runs status summary total totals verification
"""
_CHECK_TEXT = "actions check checks ci github pipeline run runs status workflow workflows"
_TEST_TEXT = """
    added affected complete entire existing focused have new project pytest python related
    relevant repo repository spec specs suite suites targeted test tests updated
"""
_BUILD_TEXT = """
    app application build builds clean cleanly code compile compiled compiles everything fine
    new production project repo repository successfully
"""
_PLAIN_BUILDS = {*_PLAIN_TEXT.split(), *_BUILD_TEXT.split()}
_PLAIN_CHECKS = {*_PLAIN_TEXT.split(), *_CHECK_TEXT.split()}
_PLAIN_TESTS = {*_PLAIN_TEXT.split(), *_TEST_TEXT.split()}
_ARTICLE = re.compile(r"\b(?:all|every|our|the|these|those)\b", re.IGNORECASE)
_REPORT_WORDS = set(_REPORT_TEXT.split())
_ARTICLES = {"all", "every", "our", "the", "these", "those"}
_SCOPE_TEXT = """
    -k -m -t -g -run -skip --deselect --exclude --filter --grep --ignore --ignore-glob
    --last-failed --lf --name --skip --stepwise --sw --test-name-pattern --testNamePattern
    --testPathIgnorePatterns --testPathPattern --testPathPatterns
"""
_ATTACHED_PICK = re.compile(r"-[km]\w.{0,400}", re.DOTALL)
_SCOPE_FLAGS = set(_SCOPE_TEXT.split())
# The word after one of these is no test path.
_NO_PATH_TEXT = """
    -c -n -o -p -r -W --basetemp --confcutdir --config --cov --cov-config --cov-report --dist
    --durations --junit-prefix --junit-xml --junitprefix --junitxml --log-file --maxfail
    --numprocesses --override-ini --rootdir --tb --timeout
"""
_NO_PATH_FLAGS = set(_NO_PATH_TEXT.split())
# The new end of a ref that ``git push`` moved.
_NEW_TIP = re.compile(r"\.{2,3}([0-9a-f]{7,40})\s")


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
    shown = _named_repositories(item) or linked or _home_repositories(item, ledger)
    return len(wanted) == 1 and shown == wanted


# The folders that the git and ``gh`` commands of the call ran in. Two repositories can lie below
# one session folder, so only the same folder is known to be the same repository.
def _git_folders(item: Evidence) -> set[str]:
    ran = [s for s in item.segments if git_verb(s) or s.program == "gh"]
    return set([git_folder(segment) for segment in ran] or [item.call.cwd]) - {""}


# The repositories that git talked to, without one in the command, in the folder of ``cited``.
def _home_repositories(cited: Evidence, ledger: Ledger) -> set[str]:
    found: set[str] = set()
    folders = _git_folders(cited)
    for item in ledger.newest(whole_session=True):
        # A folder can get another remote after the cited call.
        later = item.index > cited.index
        if later or len(folders) != 1 or _git_folders(item) != folders:
            continue
        if any(map(item.runs_git, _REMOTE_VERBS)):
            found.update(_REMOTE.findall(item.text))
        elif item.opened and not _named_repositories(item):
            found.update(repository for repository, _ in pull_links(item.text))
    return {repository.lower() for repository in found}


# Whether the evidence shows each branch, remote or place that the claim names.
def _same_target(claim: Claim, item: Evidence) -> bool:
    before, _, after = claim.clause.partition(claim.text)
    part = _PART_END.split(before)[-1] + claim.text + _PART_END.split(after)[0]
    target = _TARGET.search(part)
    into = [_branch_name(part, target)] if target else []
    names = [*into, *code_tokens(part)]
    if claim.kind != "committed":
        names += _PLAIN_PATH.findall(_NOT_WORDS.sub(" ", part))
    # A year can be a branch. Only the word after "to" is known to be one.
    names = [name for name in names if _is_place(name) or (name in into and name.isdecimal())]
    bases = [name for name in names if name in _MAIN or name in into]
    if claim.kind == "merged" and not all(_shows_base(claim, name, item) for name in bases):
        return False
    if claim.kind == "committed" and not _branches(claim, item).issuperset(map(_local_name, bases)):
        return False
    if claim.kind == "pushed":
        shown = _pushed_to(claim, item)
        return all(_is_destination(name, shown) for name in names)
    text = f"{item.call.command}\n{item.text}"
    return all(_holds(text, _local_name(name)) for name in names)


def _local_name(name: str) -> str:
    return name.removeprefix("origin/")


# The branches that show the claimed commits. The words of a commit message are none.
def _branches(claim: Claim, item: Evidence) -> set[str]:
    shas = claim.values.shas
    found = {
        branch
        for branch, made in item.committed.items()
        if not shas or any(same_sha(sha, made) for sha in shas)
    }
    return found or {_local_name(item.logged_branch)} - {""}


# The name without the full stop and the Markdown marks around it. "release_" keeps its last mark.
def _branch_name(text: str, target: re.Match[str]) -> str:
    name = target.group(1).rstrip(".*")
    return name.rstrip("_") if text[target.start(1) - 1] == "_" else name


# Whether the word names one place. "The remote", a commit and a PR number do not.
def _is_place(word: str) -> bool:
    return not (word.lower() in _PLAIN_TARGETS or SHA.fullmatch(word) or word.isdecimal())


# The branch that a pull request merges into: "baseRefName", or "ref" in the "base" of REST.
def _base(node: JsonObject) -> str:
    base = node.get("baseRefName", node.get("base"))
    name = base.get("ref") if isinstance(base, dict) else base
    return name if isinstance(name, str) else ""


# Whether the evidence shows that the pull request went into ``name``. Other text cannot show it:
# "git checkout main" and the title "Fix main menu" also hold the word.
def _shows_base(claim: Claim, name: str, item: Evidence) -> bool:
    refs = set(claim.values.refs)
    own = [node for node in item.nodes if outputs.pull_number(node) in {0, *refs}]
    bases = {base for node in own if (base := _base(node))}
    if not bases and {pull.number for pull in item.logged_merges} & refs:
        bases = {_local_name(item.logged_branch)}
    return bases == {_local_name(name)}


# The remote and the refs that a push names. Git uses ``--repo`` only when no plain word names a
# remote. A remote with another name than "origin" can look like a branch.
def _push_words(argv: list[str]) -> list[str]:
    pairs = list(pairwise(argv))
    plain = [w for before, w in pairs if w[:1] != "-" and not _PUSH_VALUE.fullmatch(before)]
    named = ("--repo", "origin") in pairs or "--repo=origin" in argv
    return plain or ["origin"] * named


# The places that a push went to. Only the right side of ``main:staging`` and
# ``main -> staging`` says where. When the push moved more refs, a SHA belongs to its own row.
def _pushed_to(claim: Claim, item: Evidence) -> str:
    pushes = [git_words(s) for s in item.segments if git_verb(s) == "push"]
    words = [_REFSPEC.sub(r"\1", word) for argv in pushes for word in _push_words(argv)]
    rows = [row for row in item.rows if "->" in row or row.startswith(("To ", "branch "))]
    if claim.values.shas and sum("->" in row for row in rows) > 1:
        words = [word for word in words if word == "origin"]
        own = [row for row in rows if "->" in row and _moves_to(row, claim.values.shas)]
        rows = [row for row in rows if "->" not in row]
        rows += own if len(own) == 1 else []  # Two rows do not show which SHA went where.
    return "\n".join([*words, *(_MOVED_REF.sub("", row) for row in rows)])


def _moves_to(row: str, shas: tuple[str, ...]) -> bool:
    tip = _NEW_TIP.search(row)
    return tip is not None and any(same_sha(sha, tip.group(1)) for sha in shas)


def _is_destination(target: str, shown: str) -> bool:
    name = _local_name(target)
    whole = rf"(?<![\w./-])(?:refs/(?:heads|tags)/|origin/)?{re.escape(name)}(?![\w/-]|\.\w)"
    # The address of the remote shows "owner/name". A bare name can be the one of a branch.
    address = "\n".join(row for row in shown.split("\n") if row.startswith("To "))
    found = re.search(whole, shown) is not None or ("/" in name and _holds(address, name))
    return found and (name == target or _holds(shown, "origin"))


def _holds(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-])", text) is not None


# What the claim says about which tests or checks it means: plain words and backticked names.
# "`unit` and all checks" names no check, because the part with the verb names none.
def _qualifiers(claim: Claim, plain: set[str]) -> tuple[set[str], set[str]]:
    before = claim.clause.partition(claim.text)[0]
    parts = _JOINT.split(before)
    label = _label(before) if _BARE_COUNT.match(claim.text) else ""
    own = f"{label or _subject(claim, parts[-1])} {claim.text}"
    if not _words(own) - plain and not code_tokens(own):
        return set(), set()
    # "12 unit tests and 8 integration tests" are two groups.
    if not label and not claim.text[0].isdecimal() and _is_open(claim, parts[-1]):
        own = f"{_listed(parts[:-1])} {own}"
    return _words(own) - plain, code_tokens(own)


def _has_article(claim: Claim) -> bool:
    return _WORD.findall(claim.text)[0].lower() in _ARTICLES


# Whether a list can end here: "Unit and | the API tests" and "Unit and new | API tests".
def _is_open(claim: Claim, head: str) -> bool:
    return not head.strip() if _has_article(claim) else _is_name(head)


# The words directly before the claim that belong to it: "Frontend unit | tests pass".
def _subject(claim: Claim, head: str) -> str:
    if _has_article(claim):
        return ""
    if _is_name(head):
        return _ARTICLE.split(head)[-1]
    *rest, near = head.split() or [""]
    return "" if rest and _STATEMENT.fullmatch(near) else near


# The name of the tests or checks in the label before a bare count, without report words.
def _label(before: str) -> str:
    end = _LABEL_END.search(before)
    if end is None:
        return ""
    text = _LABEL_VERB.sub("", _ASIDE.sub("", before[: end.start()]).strip(" *_"))
    noun = _LABEL_NOUN.search(text)
    if noun is None:
        short = len(text.split()) <= _MAX_LABEL_WORDS and end.group().startswith(":")
        text = text if short and _is_name(text) else ""
    elif names := list(takewhile(_is_name, reversed(_JOINT.split(text)[::2]))):
        text = " ".join(names)
    else:
        text = "" if _STATEMENT.search(noun.group()) else noun.group()
    return " ".join(word for word in text.split() if word.lower() not in _REPORT_WORDS)


# The names before the last "and" of a list, such as "The `unit`, `docs` and ".
def _listed(parts: list[str]) -> str:
    if not parts or not _LIST_JOINT.fullmatch(parts[-1]):
        return ""
    return " ".join(takewhile(_is_name, reversed(parts[::2])))


# Whether "all" or "full" before the "and" also covers the claim: "The full lint and test suite".
def _shares_whole(claim: Claim) -> bool:
    parts = _JOINT.split(claim.clause.partition(claim.text)[0])
    if parts[-1].strip() or _has_article(claim):
        return False
    return not claim.text[0].isdecimal() and _WHOLE.search(_listed(parts[:-1])) is not None


def _is_name(part: str) -> bool:
    text = _NOT_WORDS.sub("", part)
    return len(part.split()) <= _MAX_NAME_WORDS and _STATEMENT.search(text) is None


def _words(text: str) -> set[str]:
    return {word.lower() for word in _WORD.findall(_NOT_WORDS.sub(" ", text))}


# Where the claim says that the tests or checks ran, or an empty string.
def _where(claim: Claim) -> str:
    found = _WHERE.match(claim.clause.partition(claim.text)[2])
    name = found.group(1).rstrip(".:") if found else ""
    known = name.startswith(("#", "http")) or not _is_place(name)
    return "" if known or not re.search(r"[A-Za-z]", name) else name


# The rows that a check claim is about, or nothing when it names a check in another form than
# the full name of a row. A part of a name can stand for several checks.
def claimed_rows(claim: Claim, rows: list[CheckRow]) -> list[CheckRow]:
    words, named = _qualifiers(claim, _PLAIN_CHECKS)
    known = {row.name for row in rows}
    beside = {token for token in code_tokens(claim.clause) if not SHA.fullmatch(token)}
    if words or not beside <= known or _where(claim) not in {"", *known}:
        return []
    chosen = named | ({_where(claim)} & known)
    if not chosen:
        return rows
    return [row for row in rows if row.name in chosen] if beside <= chosen else []


# Whether a run covers every test, file or area that the claim names.
def covers_tests(claim: Claim, segments: Iterable[Segment], *, whole: bool) -> bool:
    if (_shares_whole(claim) and not whole) or _ON_BRANCH.search(claim.clause):
        return False
    ran = list(segments)
    argvs = [segment.argv for segment in ran]
    words, named = _qualifiers(claim, _PLAIN_TESTS)
    tokens = {token for token in code_tokens(claim.clause) if _names_test(token)}
    tokens |= {token for token in named if _is_place(token)}
    areas = words | ({_where(claim)} - {""} - tokens)
    return all(any(_selects(argv, token) for argv in argvs) for token in tokens) and all(
        any(_runs_area(s.argv, area) or (whole and _is_home(s, area)) for s in ran)
        for area in areas
    )


# Whether a run without a path is one of the area: by its runner, or by the folder it ran in. A
# whole run has the unit tests, but a run in a test folder is no whole run.
def _is_home(segment: Segment, area: str) -> bool:
    whole = "unit" if _TEST_FOLDERS.isdisjoint(segment.cwd.split("/")) else ""
    return _names_area({whole, segment.program, basename(segment.cwd)}, area)


# Whether the build commands name each target that the claim names: "The frontend build".
def covers_build(claim: Claim, segments: Iterable[Segment]) -> bool:
    words, named = _qualifiers(claim, _PLAIN_BUILDS)
    asked = words | named | ({_where(claim)} - {""})
    texts = [text for segment in segments for text in (*segment.argv, basename(segment.cwd))]
    shown = {part for text in texts for part in _PART.findall(text.lower())}
    return all(shown.issuperset(_PART.findall(name.lower())) for name in asked)


_TOKEN = re.compile(r"[\w./:\[\]-]{1,400}")


def _names_test(word: str) -> bool:
    return word != "pytest" and "test" in word and _TOKEN.fullmatch(word) is not None


# Whether a flag picks or drops single tests, so that the paths do not say what ran.
def _picks(argv: list[str]) -> bool:
    return any(
        word.partition("=")[0] in _SCOPE_FLAGS or _ATTACHED_PICK.fullmatch(word) for word in argv
    )


# Whether the arguments select the test, the file or the area that ``name`` names.
def _selects(argv: list[str], name: str) -> bool:
    picks = [word for word in argv if _picks([word])]
    exact = picks == ["-k"] and any(w == "-k" and value == name for w, value in pairwise(argv))
    file, _, _ = name.partition("::")
    wanted = {name, file} if "::" in name else {name}
    ends = (*(f"/{word}" for word in wanted), f"::{name}")
    shown = any(word in wanted or word.endswith(ends) for word in _operands(argv))
    return exact or (shown and not _picks(argv)) or (name.isalnum() and _runs_area(argv, name))


# The words that can name a test: no program, no option, and no value of one without a test in it.
def _operands(argv: list[str]) -> list[str]:
    found = [word for flag, word in pairwise(argv) if flag not in _NO_PATH_FLAGS]
    return [word for word in found if not word.startswith("-")]


# Whether a path of the run ends in the area, as one full part of a name: ``hook`` in
# ``tests/hooks``. A path below it, or one test of a file, is only a part of the area.
def _runs_area(argv: list[str], area: str) -> bool:
    paths = [word for word in _operands(argv) if "::" not in word]
    ends = {path.rstrip("/").rpartition("/")[2] for path in paths}
    return _names_area(ends, area) and not _picks(argv)


def _names_area(names: set[str], area: str) -> bool:
    parts = {part.rstrip("s") for name in names for part in _PART.findall(name.lower())}
    return {part.rstrip("s") for part in _PART.findall(area.lower())} <= parts


# Whether a check script says that its list misses a check run that it waits for.
def misses_checks(claim: Claim, item: Evidence) -> bool:
    keys = ("MissingRequiredChecks", "ChecksIncomplete")
    states = {plain_text(node.get("RequiredState", "SUCCESS")) for node in item.nodes}
    unsure = "required" in claim.values.flags and states - {"SUCCESS"}
    return bool(unsure) or any(node.get(key) for node in item.nodes for key in keys)
