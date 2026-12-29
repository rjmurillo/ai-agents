"""What kind of command a shell segment is: test, build, deploy, check list, git verb."""

from __future__ import annotations

import ast
import re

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
_BUILD_VERBS = {
    "cargo": {"build"},
    "go": {"build"},
    "dotnet": {"build", "publish"},
    "npm": {"build"},
    "pnpm": {"build"},
    "yarn": {"build"},
    "bun": {"build"},
    "vite": {"build"},
    "next": {"build"},
    "docker": {"build"},
    "uv": {"build"},
    "gradle": {"build", "assemble"},
    "mvn": {"package", "compile", "install"},
    "swift": {"build"},
    "make": {"all", "build"},
}
_BUILD_PROGRAMS = {"tsc", "msbuild", "webpack", "esbuild", "ninja", "build_all.py"}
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
_NO_ACTION = {"--dry-run", "--version", "--help", "-h"}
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
# Modules that start no process and load no other code.
_PLAIN_MODULES = {
    "__future__",
    "ast",
    "collections",
    "csv",
    "datetime",
    "difflib",
    "functools",
    "hashlib",
    "itertools",
    "json",
    "math",
    "pathlib",
    "re",
    "string",
    "sys",
    "textwrap",
    "tomllib",
    "yaml",
}
_LOADS_CODE = {"__import__", "compile", "eval", "exec", "modules", "os"}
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


def git_verb(segment: Segment) -> str:
    """The git subcommand of a segment, or an empty string."""
    argv = segment.argv
    if segment.program != "git":
        return ""
    index = 1
    while index < len(argv) and argv[index].startswith("-"):
        index += 2 if argv[index] in {"-C", "-c", "--git-dir", "--work-tree"} else 1
    return argv[index] if index < len(argv) else ""


def flags(segment: Segment) -> set[str]:
    """The option words of a segment, each without its ``=value``."""
    return {word.split("=", 1)[0] for word in segment.argv[1:] if word.startswith("-")}


def is_dry_run(segment: Segment) -> bool:
    """Whether the flags say, or can say, that the command changes nothing."""
    found = flags(segment)
    if found & _NO_ACTION:
        return True
    return git_verb(segment) == "push" and any(_PUSH_DRY_RUN.fullmatch(flag) for flag in found)


def lists_commits(segment: Segment) -> bool:
    """Whether a SHA at the start of an output line is a commit, by the command's own rules."""
    words = " ".join(segment.argv[1:])
    if segment.program == "gh":
        return _COMMIT_FIELD.search(words) is not None
    if _OTHER_OBJECT.search(words):
        return False
    verb = git_verb(segment)
    return verb in _COMMIT_VERBS or (verb == "rev-parse" and ":" not in words)


def lists_objects(segment: Segment) -> bool:
    """Whether a git command prints IDs that can belong to a tree, a blob, or a tag."""
    verb = git_verb(segment)
    if verb == "ls-files" and not flags(segment) & {"-s", "--stage", "--format"}:
        return False
    return verb in _PRINTS_IDS and not lists_commits(segment)


def lists_subjects(segment: Segment) -> bool:
    """Whether a git command prints a SHA and the subject of its commit on one line."""
    return git_verb(segment) in _PRINTS_SUBJECTS


def logs_default_branch(segment: Segment) -> bool:
    """Whether the segment is a ``git log`` of the remote default branch and of nothing else."""
    if git_verb(segment) != "log":
        return False
    words = segment.argv[segment.argv.index("log") + 1 :]
    words = words[: words.index("--")] if "--" in words else words
    options = [word for word in words if word.startswith("-")]
    pairs = zip(["", *words], words, strict=False)
    refs = [word for before, word in pairs if not word.startswith("-") and before != "-n"]
    known = all(map(_ONE_REF_FLAG.fullmatch, options))
    return known and len(refs) == 1 and refs[0].rsplit("..", 1)[-1] in _DEFAULT_BRANCH


def has_pattern_flag(segment: Segment) -> bool:
    """Whether a flag gives the pattern, so that the first plain word is a file."""
    return any(map(_PATTERN_FLAG.fullmatch, segment.argv[1:]))


def shows_no_result(segment: Segment) -> bool:
    """Whether the segment prints no result line, or only one from its input or its files."""
    if not segment.argv or git_verb(segment) in _QUIET_GIT or _lists_rows(segment):
        return True
    return segment.program in _QUIET | SHOWS_FILES or _only_computes(segment)


def _lists_rows(segment: Segment) -> bool:
    """Whether a ``git log`` or ``git diff`` prints one short row for a commit or a file."""
    verb = git_verb(segment)
    found = {flag for flag in flags(segment) if not _COUNT_FLAG.fullmatch(flag)}
    if verb == "log":
        return "--oneline" in found and found <= _LOG_FLAGS
    return verb == "diff" and bool(found & _FILE_ROWS) and found <= _DIFF_FLAGS


def _only_computes(segment: Segment) -> bool:
    """Whether this is Python code in the command itself that can start no other process.

    ``speech`` reads such code for print calls, so its own output is known.
    """
    argv = segment.argv
    code = segment.heredoc or (argv[2] if argv[1:2] == ["-c"] and len(argv) > 2 else "")
    python = segment.program.startswith("python")
    return python and bool(code) and _is_plain_code(code)


def _is_plain_code(code: str) -> bool:
    try:
        nodes = list(ast.walk(ast.parse(code)))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    used: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            used.update(name.name.split(".")[0] for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            used.add((node.module or "").split(".")[0])
    named = {node.id for node in nodes if isinstance(node, ast.Name)}
    named |= {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    return used <= _PLAIN_MODULES and not named & _LOADS_CODE


def _verb_match(segment: Segment, table: dict[str, set[str]]) -> bool:
    verbs = table.get(segment.program, set())
    head = [word for word in segment.argv[1:5] if word != "run"]
    return any(word in verbs for word in head[:2])


def is_test(segment: Segment) -> bool:
    """Whether the segment starts a test runner."""
    return segment.program in _TEST_PROGRAMS or _verb_match(segment, _TEST_VERBS)


def is_build(segment: Segment) -> bool:
    """Whether the segment starts a build."""
    if is_dry_run(segment) or (segment.program == "make" and "-n" in segment.argv):
        return False
    if segment.program == "cmake":
        return "--build" in segment.argv
    if segment.program == "make" and len(segment.argv) == 1:
        return True
    return segment.program in _BUILD_PROGRAMS or _verb_match(segment, _BUILD_VERBS)


def is_deploy(segment: Segment) -> bool:
    """Whether the segment starts a deploy."""
    named = segment.program.startswith("deploy.")
    return (named or _verb_match(segment, _DEPLOY_VERBS)) and not is_dry_run(segment)


def lists_checks(segment: Segment) -> bool:
    """Whether the segment lists check runs once. ``--watch`` repeats the list."""
    listed = segment.program == "gh" and segment.argv[1:3] == ["pr", "checks"]
    return (listed or segment.program == "get_pr_checks.py") and "--watch" not in flags(segment)


def lists_all_checks(segment: Segment) -> bool:
    """Whether every flag of a check list is known to hide no row."""
    return flags(segment) <= _WHOLE_LIST | _REQUIRED_ONLY


def lists_required_checks(segment: Segment) -> bool:
    """Whether the segment lists only the required check runs."""
    return bool(flags(segment) & _REQUIRED_ONLY)
