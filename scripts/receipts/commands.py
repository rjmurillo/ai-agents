"""What kind of command a shell segment is: test, build, deploy, check list, git verb."""

from __future__ import annotations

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
_CHECK_FILTERS = ("--jq", "-q", "--template", "-t")
_SPEAKERS = {"echo", "printf"}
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


def git_verb(segment: Segment) -> str:
    """The git subcommand of a segment, or an empty string."""
    argv = segment.argv
    if segment.program != "git":
        return ""
    index = 1
    while index < len(argv) and argv[index].startswith("-"):
        index += 2 if argv[index] in {"-C", "-c", "--git-dir", "--work-tree"} else 1
    return argv[index] if index < len(argv) else ""


def is_dry_run(segment: Segment) -> bool:
    """Whether the flags say that the command changes nothing."""
    flags = {word.split("=", 1)[0] for word in segment.argv[1:]}
    return bool(flags & _NO_ACTION) or (git_verb(segment) == "push" and "-n" in flags)


def prints_its_words(segment: Segment) -> bool:
    """Whether the command can print text that the agent wrote in it."""
    return segment.program in _SPEAKERS or bool(segment.heredoc) or segment.argv[1:2] == ["-c"]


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
    if "--watch" in segment.argv:
        return False
    listed = segment.program == "gh" and segment.argv[1:3] == ["pr", "checks"]
    return listed or segment.program == "get_pr_checks.py"


def filters_checks(segment: Segment) -> bool:
    """Whether the flags of a check list can hide a row."""
    flags = {word.split("=", 1)[0] for word in segment.argv[1:]}
    return bool(flags & set(_CHECK_FILTERS))
