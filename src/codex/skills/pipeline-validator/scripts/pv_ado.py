"""Azure DevOps target, argument checks, and git and ``az`` calls for pipeline-validator.

The ``origin`` remote names the repository. Its organization and project must
equal ``--org`` and ``--project``, so a run cannot trigger pipelines or edit a
PR in one place while the code goes to another. Azure CLI values use the
``--name=value`` form, so a value that starts with ``-`` is never a flag.

Stdlib only, Python 3.10 floor.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple, NoReturn
from urllib.parse import quote, unquote

from pv_exec import MISSING_CODE, TIMEOUT_CODE, Outcome, run
from pv_protocol import OUTPUT_FORMATS, Json, JsonValue, Result, emit

# az runs from here, never from the checkout: some installs start it with
# "python -m azure.cli", which imports modules from the working directory.
AZ_CWD = Path(__file__).resolve().parent
DEFAULT_ORG = "https://microsoft.visualstudio.com"
DEFAULT_PROJECT = "Windows Defender"
COMMON_REASONS = frozenset(
    {
        "invalid-args",
        "tool-missing",
        "not-a-repo",
        "detached-head",
        "not-azure-devops",
        "target-mismatch",
        "auth-failed",
        "ado-error",
    }
)
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,99}")
ORG = r"[A-Za-z0-9][A-Za-z0-9-]{0,61}"
ORG_RE = re.compile(
    rf"https://(?:({ORG})\.visualstudio\.com|dev\.azure\.com/({ORG}))/?", re.IGNORECASE
)
# The https and ssh forms Azure DevOps prints for a clone URL. Any other
# scheme (ext::, file://, http://) or host matches none of them. The userinfo
# takes plain characters only: a "#", "?", or "\" there ends the host for git,
# so https://evil.test#@dev.azure.com/ would push to evil.test.
USERINFO = r"(?:[A-Za-z0-9._~%:+=-]*@)?"
# The path of an https form. A repository named after its project has the short
# form /_git/<repo>.
REPO_PATH = (
    r"(?:defaultcollection/)?(?:(?P<project>[^/?#]+)/)?"
    r"_git/(?:_optimized/|_full/)?(?P<repo>[^/?#]+)"
)
SSH_HOST = (
    r"(?:ssh://)?(?:[A-Za-z0-9._-]+@)?"
    r"(?:ssh\.dev\.azure\.com|vs-ssh\.visualstudio\.com)(?::22)?"
)
REMOTE_RES = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"https://{USERINFO}dev\.azure\.com/(?P<org>{ORG})/{REPO_PATH}",
        rf"https://{USERINFO}(?P<org>{ORG})\.visualstudio\.com/{REPO_PATH}",
        rf"{SSH_HOST}[:/]v3/(?P<org>[^/]+)/(?P<project>[^/]+)/(?P<repo>[^/]+)",
    )
)
# Word-bounded: a bare 401 would match inside an error code such as TF401444.
AUTH_RE = re.compile(
    r"az (?:devops )?login|\btf400813\b|(?<![a-z0-9])40[13](?![0-9])|\bunauthorized\b"
    r"|\bauthentication (?:failed|required)\b|requires user authentication"
    r"|could not read username|permission denied"
)
TOOL_RE = re.compile(r"az extension add|is not installed|misspelled or not recognized")


class Failure(NamedTuple):
    """Why a step stopped. ``output`` is everything the failed command printed."""

    code: int
    reason: str
    detail: str = ""
    output: str = ""


class StopError(Exception):
    """A step failed. The script prints ``STOP: <reason> <detail>`` and exits ``code``."""

    def __init__(self, code: int, reason: str, detail: str = "", output: str = "") -> None:
        super().__init__(detail)
        self.failure = Failure(code, reason, detail, output)


def as_dict(value: JsonValue) -> Json:
    """Read ``value`` as an object.

    Returns:
        ``value``, or an empty dict when it is anything else.
    """
    return value if isinstance(value, dict) else {}


def as_list(value: JsonValue) -> list[JsonValue]:
    """Read ``value`` as an array.

    Returns:
        ``value``, or an empty list when it is anything else.
    """
    return value if isinstance(value, list) else []


def int_field(record: Json, key: str, what: str) -> int:
    """Read an integer that the script cannot go on without.

    Returns:
        The integer.

    Raises:
        StopError: The field is absent or no integer.
    """
    value = record.get(key)
    if isinstance(value, int):
        return value
    raise StopError(3, "ado-error", f"{what} has no integer {key}")


class Parser(argparse.ArgumentParser):
    """An argparse parser that raises instead of printing usage and exiting."""

    def __init__(self, prog: str) -> None:
        super().__init__(prog=prog, allow_abbrev=False, add_help=False)
        self.add_argument("--output-format", choices=OUTPUT_FORMATS, default="auto")
        self.add_argument("--org", type=org_url, default=DEFAULT_ORG)
        self.add_argument("--project", type=project_name, default=DEFAULT_PROJECT)

    def error(self, message: str) -> NoReturn:
        """Turn a parse error into a STOP.

        Raises:
            StopError: Always, with reason ``invalid-args``.
        """
        raise StopError(2, "invalid-args", f"{self.prog}: {message}")


def org_url(value: str) -> str:
    """Check an organization URL for argparse.

    Returns:
        The URL without a final slash.

    Raises:
        argparse.ArgumentTypeError: ``value`` is no Azure DevOps organization.
    """
    if not ORG_RE.fullmatch(value):
        message = "org must be https://<org>.visualstudio.com or https://dev.azure.com/<org>"
        raise argparse.ArgumentTypeError(message)
    return value.rstrip("/")


def project_name(value: str) -> str:
    """Check a project name for argparse.

    Returns:
        ``value``.

    Raises:
        argparse.ArgumentTypeError: ``value`` holds a character no project name has.
    """
    if not NAME_RE.fullmatch(value):
        message = f"project must match {NAME_RE.pattern}"
        raise argparse.ArgumentTypeError(message)
    return value


def bounded_int(low: int, high: int) -> Callable[[str], int]:
    """Make an argparse type that accepts a plain integer from ``low`` to ``high``.

    Returns:
        The check function.
    """

    def check(value: str) -> int:
        if not re.fullmatch(r"[0-9]{1,10}", value) or not low <= int(value) <= high:
            message = f"expected an integer {low} to {high}"
            raise argparse.ArgumentTypeError(message)
        return int(value)

    return check


RUN_ID = bounded_int(1, 2_147_483_647)


class Target(NamedTuple):
    """The Azure DevOps repository that ``origin`` names, plus the checkout root."""

    org: str
    project: str
    repo: str
    root: Path

    @property
    def scope(self) -> list[str]:
        """The organization and project options of an ``az`` call."""
        return [f"--organization={self.org}", f"--project={self.project}"]

    def run_url(self, run_id: int) -> str:
        """Build the web address of a run.

        Returns:
            The URL.
        """
        return f"{self.org}/{quote(self.project)}/_build/results?buildId={run_id}"

    def pr_url(self, pr_id: int) -> str:
        """Build the web address of a PR.

        Returns:
            The URL.
        """
        return f"{self.org}/{quote(self.project)}/_git/{quote(self.repo)}/pullrequest/{pr_id}"

    def git(self, *args: str, timeout: float = 120) -> Outcome:
        """Run ``git`` in the checkout.

        Returns:
            What git returned.
        """
        return git(self.root, *args, timeout=timeout)

    def head(self) -> str:
        """Read the commit id of HEAD.

        Returns:
            The full id.

        Raises:
            StopError: The repository has no commit.
        """
        found = self.git("rev-parse", "--verify", "HEAD")
        if found.code != 0:
            raise StopError(2, "not-a-repo", error_line(found))
        commit: str = found.stdout.strip()
        return commit

    def branch(self) -> str:
        """Read the current branch.

        Returns:
            Its short name.

        Raises:
            StopError: HEAD is detached.
        """
        name: str = self.git("branch", "--show-current").stdout.strip()
        if not name:
            raise StopError(1, "detached-head", "HEAD is not on a branch")
        return name

    def origin_head(self, branch: str) -> str:
        """Read the commit this checkout last saw at ``branch`` of ``origin``.

        Returns:
            Its id, or an empty string when the checkout does not track the branch.
        """
        ref = f"refs/remotes/origin/{branch}"
        seen: str = self.git("rev-parse", "--verify", "--quiet", ref).stdout.strip()
        return seen

    def fetch(self, branch: str) -> None:
        """Ask ``origin`` for ``branch``. A single-branch clone tracks no other branch.

        Raises:
            StopError: ``origin`` has no such branch, or gave no answer.
        """
        refs = f"+refs/heads/{branch}:refs/remotes/origin/{branch}"
        got = self.git("fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "origin", refs)
        if got.code != 0:
            absent = "couldn't find remote ref" in got.stderr
            detail = f"origin has no branch {branch}"
            raise StopError(*(Failure(1, "head-not-pushed", detail) if absent else failure(got)))


def git(cwd: Path, *args: str, timeout: float = 120) -> Outcome:
    """Run ``git`` in ``cwd``.

    Returns:
        What git returned.
    """
    return run(["git", *args], cwd, timeout)


def az(args: list[str]) -> JsonValue:
    """Run ``az <args>`` and parse its JSON.

    Returns:
        The parsed answer, or None for an empty one.

    Raises:
        StopError: The call failed, or its answer is not JSON.
    """
    outcome = run(["az", *args, "--output=json", "--only-show-errors"], AZ_CWD)
    if outcome.code != 0:
        raise StopError(*failure(outcome))
    try:
        answer: JsonValue = json.loads(outcome.stdout or "null")
    except json.JSONDecodeError:
        raise StopError(3, "ado-error", "az returned output that is not JSON") from None
    return answer


def az_dict(args: list[str]) -> Json:
    """Run ``az <args>`` for one JSON object.

    Returns:
        The object.

    Raises:
        StopError: The call failed, or its answer is no object.
    """
    answer = az(args)
    if isinstance(answer, dict):
        return answer
    raise StopError(3, "ado-error", "az returned no JSON object")


def parse_remote(url: str) -> tuple[str, str, str] | None:
    """Read an Azure DevOps clone URL.

    Returns:
        The organization, project, and repository, or None for any other URL.
    """
    url = url.strip().removesuffix("/")
    match = next((found for pattern in REMOTE_RES if (found := pattern.fullmatch(url))), None)
    if not match:
        return None
    org, repo = unquote(match["org"]), unquote(match["repo"])
    project = unquote(match["project"] or match["repo"])
    safe = all(NAME_RE.fullmatch(name) for name in (org, project, repo))
    return (org, project, repo) if safe else None


def checkout_root(cwd: Path) -> Path:
    """Find the top folder of the checkout that holds ``cwd``.

    Returns:
        The folder.

    Raises:
        StopError: Git is missing, or ``cwd`` is in no repository.
    """
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top.code == MISSING_CODE:
        raise StopError(2, "tool-missing", "git not found")
    root = top.stdout.strip()
    if top.code != 0 or not root:
        raise StopError(2, "not-a-repo", error_line(top))
    return Path(root)


def find_target(args: argparse.Namespace, cwd: Path) -> Target:
    """Find the repository that ``origin`` names, for fetch and for push.

    Returns:
        The target.

    Raises:
        StopError: ``origin`` is not one Azure DevOps repository, or not the wanted one.
    """
    root = checkout_root(cwd)
    found = {
        parse_remote(url)
        for push in ([], ["--push"])
        for url in git(root, "remote", "get-url", "--all", *push, "origin").stdout.split("\n")
        if url.strip()
    }
    origin = found.pop() if len(found) == 1 else None
    if not origin:
        raise StopError(2, "not-azure-devops", "origin is not one Azure DevOps repository")
    org, project, repo = origin
    wanted = ORG_RE.fullmatch(args.org)
    wanted_orgs = {name.lower() for name in (wanted.groups() if wanted else ()) if name}
    if org.lower() not in wanted_orgs or project.lower() != args.project.lower():
        detail = (
            f"origin is org https://dev.azure.com/{org} project {project}; "
            f"the arguments name org {args.org} project {args.project}"
        )
        raise StopError(2, "target-mismatch", detail)
    return Target(args.org, args.project, repo, root)


def failure(outcome: Outcome) -> Failure:
    """Map a failed command to a declared STOP reason and its ADR-035 code.

    Returns:
        The arguments of the StopError to raise.
    """
    output = f"{outcome.stderr}\n{outcome.stdout}"
    if outcome.code == TIMEOUT_CODE:
        code, reason = 3, "ado-error"
    elif outcome.code == MISSING_CODE or TOOL_RE.search(output.lower()):
        code, reason = 2, "tool-missing"
    elif is_auth_failure(outcome):
        code, reason = 4, "auth-failed"
    else:
        code, reason = 3, "ado-error"
    return Failure(code, reason, error_line(outcome), output)


def is_auth_failure(outcome: Outcome) -> bool:
    """Tell whether the command output names a sign-in or access problem.

    Returns:
        True for such a problem. A stopped command names no reason.
    """
    text = f"{outcome.stderr}\n{outcome.stdout}".lower()
    return outcome.code != TIMEOUT_CODE and bool(AUTH_RE.search(text))


def error_line(outcome: Outcome) -> str:
    """Pick the line that says what went wrong.

    Returns:
        The first stderr line that holds text, or the exit code.
    """
    lines = (line.strip() for line in outcome.stderr.splitlines())
    return next((line for line in lines if line), f"exit {outcome.code}")


def format_hint(argv: list[str]) -> str:
    """Read the requested format even when the rest of ``argv`` fails to parse.

    Returns:
        The last format that ``argv`` names, or ``auto``.
    """
    hint = "auto"
    for index, value in enumerate(argv):
        if value.startswith("--output-format="):
            hint = value.split("=", 1)[1]
        elif value == "--output-format":
            hint = "".join(argv[index + 1 : index + 2])
    return hint if hint in OUTPUT_FORMATS else "auto"


Act = Callable[[argparse.Namespace, Target, Result], Result]


def build_result(
    argv: list[str], parser: Parser, reasons: frozenset[str], act: Act, cwd: Path | None = None
) -> Result:
    """Parse ``argv``, find the target, and run ``act``. Every failure is a STOP.

    Returns:
        The ended result.
    """
    result = Result(parser.prog, reasons, [])
    try:
        args = parser.parse_args(argv)
        target = find_target(args, cwd or Path.cwd())
        result = result._replace(root=target.root)
        return act(args, target, result)
    except StopError as exc:
        return result.stop(exc.failure.reason, exc.failure.code, exc.failure.detail)


def script_main(parser: Parser, reasons: frozenset[str], act: Act, argv: list[str]) -> int:
    """Run one entry script and print its result lines.

    Returns:
        The exit code.
    """
    code: int = emit(build_result(argv, parser, reasons, act), format_hint(argv))
    return code
