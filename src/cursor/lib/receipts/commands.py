"""What kind of command a shell segment is: test, build, deploy, check list, git verb."""

from __future__ import annotations

import re
from itertools import pairwise
from typing import TYPE_CHECKING

from .shell import GIT_VALUE_FLAGS

if TYPE_CHECKING:
    from .shell import Segment

_TEST_PROGRAMS = {
    "pytest",
    "py.test",
    "unittest",
    "jest",
    "vitest",
    "mocha",
    "ava",
    "tox",
    "nox",
    "ctest",
    "rspec",
    "phpunit",
    "Invoke-Pester",
}
_TEST_VERBS = {
    "cargo": {"test", "nextest"},
    "go": {"test"},
    "dotnet": {"test"},
    "npm": {"test", "t"},
    "pnpm": {"test"},
    "yarn": {"test"},
    "bun": {"test"},
    "deno": {"test"},
    "node": {"--test"},
    "make": {"test", "check"},
    "gradle": {"test"},
    "mvn": {"test", "verify"},
    "swift": {"test"},
}
_SAYS_BUILD = {"bun", "cargo", "docker", "go", "next", "npm", "pnpm", "swift", "uv", "vite", "yarn"}
_BUILD_VERBS = {
    "dotnet": {"build", "publish"},
    "gradle": {"build", "assemble"},
    "mvn": {"package", "compile", "install"},
    "make": {"all", "build"},
}
_BUILD_PROGRAMS = {"tsc", "msbuild", "webpack", "esbuild", "ninja", "build_all.py"}
_ANY_WORD = re.compile(r".*", re.DOTALL)
_RUNS_EVERY_WORD = {"gradle", "make", "mvn"}
# After one of these words, "build" is a package, an image, a filter or an argument.
_BEFORE_BUILD = re.compile(
    r"(?!(?:add|bench|check|clean|create|exec|get|help|i|info|init|inspect|install|link|lint|list|ls|"
    r"pip|pull|push|remove|rm|rmi|show|start|stop|tag|test|tool|uninstall|update|upgrade|view|why)$).*"
)
_DEPLOY_VERBS = {
    "wrangler": {"deploy", "publish"},
    "kubectl": {"rollout"},
    "helm": {"install", "upgrade"},
    "vercel": {"deploy"},
    "netlify": {"deploy"},
    "firebase": {"deploy"},
    "fly": {"deploy"},
    "flyctl": {"deploy"},
    "sls": {"deploy"},
    "serverless": {"deploy"},
    "npm": {"deploy"},
    "pnpm": {"deploy"},
    "yarn": {"deploy"},
    "make": {"deploy"},
}
_NO_ACTION = {"--dry-run", "--help", "-h"}
# Programs whose ``-v`` prints the version. For others it means verbose.
_PLACE_FLAGS = {"-C", "-f", "-p", "--directory", "--file", "--prefix", "--project-dir"}
_NODE_TOOLS = {"npm", "pnpm", "yarn"}  # Their ``-f`` and ``-p`` take no value.
_SHOWS_VERSION = {"docker", "gradle", "make", "mvn", "npm", "tsc", "vite", "webpack"}
_MAKE_DRY_RUN = re.compile(r"-[Bbdeikqrstw]{0,8}n[a-zA-Z]{0,8}|--just-print|--recon")
_PUSH_DRY_RUN = re.compile(r"-[a-zA-Z0-9]{0,20}n[a-zA-Z0-9]{0,20}|--dr[a-z-]{0,6}")
_COMMIT_FIELD = re.compile(r"commit|oid|head", re.IGNORECASE)
_OTHER_OBJECT = re.compile(r"%[tT]\b|\^\{(?:tree|blob)\}")
_COMMIT_VERBS = {
    "log",
    "show",
    "rev-list",
    "reflog",
    "merge-base",
    "ls-remote",
    "reset",
    "checkout",
    "switch",
    "commit",
    "pull",
    "merge",
    "blame",
}
_REQUIRED_ONLY = {"--required", "--required-only"}
_WHOLE_LIST = {
    "--json",
    "--repo",
    "-R",
    "--owner",
    "--pull-request",
    "--wait",
    "--timeout-seconds",
    "--missing-grace-seconds",
    "--base-branch",
}
TEXT_PROGRAMS = {
    "cat",
    "grep",
    "rg",
    "sed",
    "head",
    "tail",
    "awk",
    "echo",
    "printf",
    "cd",
    "ls",
    "wc",
    "find",
}

# These print nothing, so they do not make a text read into a fresh result.
SILENT_PROGRAMS = {
    "",
    ":",
    "[",
    "chmod",
    "cp",
    "done",
    "exit",
    "export",
    "fi",
    "for",
    "mkdir",
    "mv",
    "rm",
    "set",
    "sleep",
    "test",
    "touch",
    "true",
    "unset",
    "wait",
    "}",
}

# Commands that change files which they do not name.
_FORMATTERS = {"black", "isort", "patch", "pre-commit", "rustfmt"}
_FORMAT_VERBS = {"fmt", "format", "lint:fix"}
_FIX_FLAGS = {"--fix", "--fix-only", "--unsafe-fixes", "--write"}
_ONLY_CHECKS = {"--check", "--check-only", "--diff", "--verify-no-changes"}

_IN_PLACE = re.compile(r"-[A-Za-z0-9]{0,6}i\S{0,200}|--in-place\S{0,200}")
_ATTACHED_SCRIPT = re.compile(r"-[ef].+|--(?:expression|file)=.*", re.DOTALL)
_ROW = r"(?:\d{1,9}|\$|/[^/]{1,200}/)"
_PRINTS_ROWS = re.compile(rf"(?:{_ROW}(?:,{_ROW})?p;? ?){{1,20}}")
# ``cut -c1-80``: wide enough for each count of a summary line.
_FROM_FIRST_COLUMN = re.compile(r"-[bc] ?1?-(?:[6-9]\d|\d{3,9})")
# The ``grep`` and ``rg`` flags that print each chosen row as it is. ``rg -r`` changes it.
_WHOLE_ROWS = re.compile(
    r"-[EFGNPaehinsvwx]{1,9}|-[ABCm]?\d{0,9}|--(?:|colou?r|line-buffered|ignore-case|text"
    r"|invert-match|extended-regexp|fixed-strings|perl-regexp|max-count|no-filename|no-heading"
    r"|no-line-number|no-messages)"
)
TAKES_PATTERN = {"grep", "rg", "sed", "awk", "jq"}
SHOWS_FILES = TAKES_PATTERN | {
    "cat",
    "cut",
    "head",
    "less",
    "more",
    "sort",
    "tac",
    "tail",
    "uniq",
    "zcat",
}
_PRINTS_IDS = {
    "log",
    "show",
    "rev-list",
    "rev-parse",
    "cat-file",
    "ls-tree",
    "ls-files",
    "hash-object",
    "write-tree",
    "for-each-ref",
    "diff-tree",
    "merge-tree",
    "mktree",
    "count-objects",
    "verify-pack",
}
_PRINTS_SUBJECTS = {"log", "show", "reflog", "branch", "reset", "checkout", "switch", "rev-list"}
_DEFAULT_BRANCH = {"origin/main", "origin/master", "origin/HEAD"}
_ONE_REF_FLAG = re.compile(
    r"-\d{1,6}|-n\d{0,6}|-i|--(?:oneline|first-parent|merges|no-merges|no-decorate|abbrev-commit"
    r"|no-color|decorate(?:=\w{1,9})?|(?:max-count|grep|since|after|until|before|author|date)=.*"
    # A format with text of its own can print a merge row that no commit has.
    r"|(?:format|pretty)=(?:oneline|t?(?:format:)?(?:%[hHs]|%[ac][dnrsIt]|[^%\w#])*))"
)
_PATTERN_FLAG = re.compile(r"-[a-zA-Z]{0,6}[ef].*|--(?:regexp|file|expression|from-file)(?:=.*)?")
# Programs that print no result line of an older run. Every other one counts as a source.
_QUIET = {
    ":",
    "[",
    "black",
    "cd",
    "chmod",
    "cmp",
    "command",
    "cp",
    "date",
    "df",
    "done",
    "echo",
    "exit",
    "export",
    "false",
    "fi",
    "for",
    "isort",
    "kill",
    "ln",
    "ls",
    "mkdir",
    "mktemp",
    "mv",
    "mypy",
    "printf",
    "pgrep",
    "pkill",
    "ps",
    "pwd",
    "rm",
    "ruff",
    "set",
    "sleep",
    "tee",
    "test",
    "touch",
    "tr",
    "trash",
    "true",
    "ulimit",
    "unset",
    "uptime",
    "wait",
    "wc",
    "}",
}
_AWK_ALL_ROWS = re.compile(r"\s{0,8}\{(?:(?!\b(?:if|next|exit)\b)[^?]){0,400}")
_PULL_COMMAND = re.compile(
    r"^pr |^search prs$|^api /?repos/[^/ ]{1,100}/[^/ ]{1,100}/pulls(?:/\d{1,9})?(?:\?|$)"
)
_PULL_SCRIPT = re.compile(r"(?:^|_)prs?_.{0,80}\.py$|_prs?\.py$")
_ANY_GIT = {"--no-pager", "-C", "-c"}
_FILE_ROWS = {"--name-only", "--name-status", "--numstat", "--quiet", "--shortstat", "--stat"}
_DIFF_FLAGS = _ANY_GIT | _FILE_ROWS | {"--cached", "--exit-code", "--staged"}
_LOG_FLAGS = _ANY_GIT | {
    "--abbrev-commit",
    "--after",
    "--all",
    "--author",
    "--before",
    "--date",
    "--decorate",
    "--first-parent",
    "--graph",
    "--grep",
    "--max-count",
    "--merges",
    "--no-color",
    "--no-decorate",
    "--no-merges",
    "--oneline",
    "--reverse",
    "--since",
    "--until",
    "-n",
}
_COUNT_FLAG = re.compile(r"-n?\d{1,6}")
_QUIET_GIT = {
    "add",
    "apply",
    "branch",
    "checkout",
    "commit",
    "fetch",
    "ls-files",
    "merge",
    "mv",
    "pull",
    "push",
    "rebase",
    "restore",
    "rev-parse",
    "rm",
    "status",
    "switch",
}


# The git subcommand of a segment, or an empty string.
def git_verb(segment: Segment) -> str:
    argv = segment.argv
    if segment.program != "git":
        return ""
    index = 1
    while index < len(argv) and argv[index].startswith("-"):
        index += 2 if argv[index] in GIT_VALUE_FLAGS else 1
    return argv[index] if index < len(argv) else ""


# The option words of a segment, each without its ``=value``.
def flags(segment: Segment) -> set[str]:
    return {word.split("=", 1)[0] for word in segment.argv[1:] if word.startswith("-")}


# Whether the flags say, or can say, that the command changes nothing. A ``--version`` with a
# value, as in ``helm upgrade --version 1.2``, picks what to install.
def is_dry_run(segment: Segment) -> bool:
    found = flags(segment)
    dry_push = git_verb(segment) == "push" and any(map(_PUSH_DRY_RUN.fullmatch, found))
    dry_make = segment.program == "make" and any(map(_MAKE_DRY_RUN.fullmatch, found))
    asks = segment.argv[-1:] == ["--version"] or segment.argv[1:] == ["-V"]
    asks = asks or (segment.argv[1:] == ["-v"] and segment.program in _SHOWS_VERSION)
    return dry_push or dry_make or asks or bool(found & _NO_ACTION)


# Whether a formatter, a fixer or ``patch`` can change any file of its folder.
def rewrites_tree(segment: Segment) -> bool:
    found = flags(segment)
    formats = segment.program in _FORMATTERS or not _FORMAT_VERBS.isdisjoint(segment.argv[1:3])
    fixes = bool(found & _FIX_FLAGS) or (segment.program in {"gofmt", "prettier"} and "-w" in found)
    reads = segment.program in TEXT_PROGRAMS | SHOWS_FILES or bool(found & _ONLY_CHECKS)
    return (formats or fixes) and not reads and not is_dry_run(segment)


# Whether a SHA at the start of an output line is a commit, by the command's own rules.
def lists_commits(segment: Segment) -> bool:
    words = " ".join(segment.argv[1:])
    if segment.program == "gh":
        return _COMMIT_FIELD.search(words) is not None
    if _OTHER_OBJECT.search(words):
        return False
    verb = git_verb(segment)
    return verb in _COMMIT_VERBS or (verb == "rev-parse" and ":" not in words)


# Whether a git command prints IDs that can belong to a tree, a blob, or a tag.
def lists_objects(segment: Segment) -> bool:
    verb = git_verb(segment)
    if verb == "ls-files" and not flags(segment) & {"-s", "--stage", "--format"}:
        return False
    return verb in _PRINTS_IDS and not lists_commits(segment)


# Whether a git command prints a SHA and the subject of its commit on one line.
def lists_subjects(segment: Segment) -> bool:
    return git_verb(segment) in _PRINTS_SUBJECTS


# The remote default branch when the segment is a ``git log`` of it and of nothing else.
def logged_branch(segment: Segment) -> str:
    if git_verb(segment) != "log":
        return ""
    words = segment.argv[segment.argv.index("log") + 1 :]
    words = words[: words.index("--")] if "--" in words else words
    options = [word for word in words if word.startswith("-")]
    pairs = zip(["", *words], words, strict=False)
    refs = [word for before, word in pairs if not word.startswith("-") and before != "-n"]
    known = all(map(_ONE_REF_FLAG.fullmatch, options))
    name = refs[0].rsplit("..", 1)[-1] if known and len(refs) == 1 else ""
    # "a...b" also lists the commits that only ``a`` has.
    return name if name in _DEFAULT_BRANCH and "..." not in refs[0] else ""


# Whether a flag gives the pattern, so that the first plain word is a file.
def has_pattern_flag(segment: Segment) -> bool:
    return any(map(_PATTERN_FLAG.fullmatch, segment.argv[1:]))


# Whether the segment asks GitHub about pull requests, or changes one.
def reads_pulls(segment: Segment) -> bool:
    words = " ".join(segment.argv[1:3])
    known = segment.program == "gh" and _PULL_COMMAND.search(words) is not None
    return known or _PULL_SCRIPT.search(segment.program) is not None


# Whether the segment prints no result line, or only one from its input or its files.
def shows_no_result(segment: Segment) -> bool:
    quiet_git = git_verb(segment) in _QUIET_GIT or _lists_rows(segment)
    known = not segment.argv or segment.program in _QUIET | SHOWS_FILES
    return known or quiet_git


# Whether a ``git log`` or ``git diff`` prints one short row for a commit or a file.
def _lists_rows(segment: Segment) -> bool:
    verb = git_verb(segment)
    found = {flag for flag in flags(segment) if not _COUNT_FLAG.fullmatch(flag)}
    if verb == "log":
        return "--oneline" in found and found <= _LOG_FLAGS
    return verb == "diff" and bool(found & _FILE_ROWS) and found <= _DIFF_FLAGS


# Whether one of the first words is such a verb. A file or folder named "build" is none.
def _verb_match(
    segment: Segment, table: dict[str, set[str]], before: re.Pattern[str] = _ANY_WORD
) -> bool:
    verbs = table.get(segment.program, set())
    pairs = pairwise(segment.argv[:5])
    places = _PLACE_FLAGS - ({"-f", "-p"} if segment.program in _NODE_TOOLS else set())
    head = [word for flag, word in pairs if word != "run" and flag not in places]
    second = segment.program in _RUNS_EVERY_WORD or any(map(before.fullmatch, head[:1]))
    return any(word in verbs for word in head[: 1 + second])


# Whether the segment starts a test runner.
def is_test(segment: Segment) -> bool:
    known = segment.program in _TEST_PROGRAMS or _verb_match(segment, _TEST_VERBS)
    return known and not is_dry_run(segment)


# Whether the segment starts a build.
def is_build(segment: Segment) -> bool:
    if is_dry_run(segment):
        return False
    if segment.program == "cmake":
        return "--build" in segment.argv
    bare_make = segment.program == "make" and set(segment.argv[1:]) <= {"make"}
    known = bare_make or segment.program in _BUILD_PROGRAMS
    # "uv add build" and "cargo test build" only name something that is called "build".
    table = {segment.program: {"build"}} if segment.program in _SAYS_BUILD else _BUILD_VERBS
    return known or _verb_match(segment, table, _BEFORE_BUILD)


# Whether the segment starts a deploy.
def is_deploy(segment: Segment) -> bool:
    named = segment.program.startswith("deploy.")
    return (named or _verb_match(segment, _DEPLOY_VERBS)) and not is_dry_run(segment)


# Whether the segment lists check runs once. ``--watch`` repeats the list.
def lists_checks(segment: Segment) -> bool:
    listed = segment.program == "gh" and segment.argv[1:3] == ["pr", "checks"]
    return (listed or segment.program == "get_pr_checks.py") and "--watch" not in flags(segment)


# Whether the segment passes on only a part of its input rows. An ``awk`` program that acts
# on every row keeps them all.
def cuts_rows(segment: Segment) -> bool:
    if segment.program.endswith("awk"):
        return not any(map(_AWK_ALL_ROWS.fullmatch, segment.argv[1:]))
    return segment.program == "tail" or drops_last_rows(segment)


# Whether the segment can hide a row that comes after a row it shows.
def drops_last_rows(segment: Segment) -> bool:
    return segment.program in {"head", "grep", "rg", "sed", "perl"}


# The files that ``sed -i`` or ``perl -i`` changes.
def edited_in_place(segment: Segment) -> list[str]:
    if segment.program not in {"sed", "perl"} or not any(map(_IN_PLACE.fullmatch, segment.argv)):
        return []
    words = [word for word in segment.argv[1:] if not word.startswith("-")]
    return words if any(map(_ATTACHED_SCRIPT.fullmatch, segment.argv)) else words[1:]


# Whether the segment can print rows that differ from its input: "1 failed, 35 passed" without
# the failure. Only the known forms that keep the start of each row do not.
def changes_rows(segment: Segment) -> bool:
    found = flags(segment)
    if segment.program in {"grep", "rg"}:
        return not all(map(_WHOLE_ROWS.fullmatch, found))
    if segment.program == "cut":
        return _FROM_FIRST_COLUMN.fullmatch(" ".join(segment.argv[1:])) is None
    if segment.program in {"perl", "sed"}:
        script = next((word for word in segment.argv[1:] if not word.startswith("-")), "")
        prints = found <= {"-n", "-nE", "-E", "-r"} and "-n" in " ".join(found)
        return not (prints and _PRINTS_ROWS.fullmatch(script))
    return segment.program == "tr" or segment.program.endswith("awk")


# Whether every flag of a check list is known to hide no row.
def lists_all_checks(segment: Segment) -> bool:
    return flags(segment) <= _WHOLE_LIST | _REQUIRED_ONLY


# Whether the segment lists only the required check runs.
def lists_required_checks(segment: Segment) -> bool:
    return bool(flags(segment) & _REQUIRED_ONLY)
