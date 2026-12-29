"""What kind of command a shell segment is: test, build, deploy, check list, git verb."""

from __future__ import annotations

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
SHOWS_FILES = {"cat", "head", "tail", "less", "more", "tac", "zcat"} | TAKES_PATTERN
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
    r"-\d{1,6}|-n\d{0,6}|-i|--(?:oneline|max-count|format|pretty|grep|since|after|until|before"
    r"|author|first-parent|merges|no-merges|decorate|no-decorate|date|abbrev-commit|no-color)"
)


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
    words = segment.argv[1:]
    if git_verb(segment) != "log" or not all(map(_ONE_REF_FLAG.fullmatch, flags(segment))):
        return False
    after_verb = words[words.index("log") + 1 :]
    named = after_verb[: after_verb.index("--")] if "--" in after_verb else after_verb
    refs = [word for word in named if not word.startswith("-") and not word.isdecimal()]
    return len(refs) == 1 and refs[0].rsplit("..", 1)[-1] in _DEFAULT_BRANCH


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
