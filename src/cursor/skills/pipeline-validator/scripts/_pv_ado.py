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
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import quote, unquote

from _pv_exec import MISSING_CODE, Outcome, run
from _pv_protocol import OUTPUT_FORMATS, Result, emit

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
_NAME = r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,99}"
_NAME_RE = re.compile(_NAME)
_ORG = r"[A-Za-z0-9][A-Za-z0-9-]{0,61}"
_ORG_RE = re.compile(
    rf"https://(?:({_ORG})\.visualstudio\.com|dev\.azure\.com/({_ORG}))/?", re.IGNORECASE
)
# The https and ssh forms Azure DevOps prints for a clone URL. Any other
# scheme (ext::, file://, http://) or host matches none of them. The userinfo
# takes plain characters only: a "#", "?", or "\\" there ends the host for git,
# so https://evil.test#@dev.azure.com/ would push to evil.test.
_USERINFO = r"(?:[A-Za-z0-9._~%:+=-]*@)?"
_REMOTE_RES = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"https://{_USERINFO}dev\.azure\.com/(?P<org>{_ORG})/(?P<rest>[^?#]+)",
        rf"https://{_USERINFO}(?P<org>{_ORG})\.visualstudio\.com/(?P<rest>[^?#]+)",
    )
)
_SSH_RE = re.compile(
    r"(?:ssh://)?(?:[A-Za-z0-9._-]+@)?(?:ssh\.dev\.azure\.com|vs-ssh\.visualstudio\.com)"
    r"(?::22)?[:/]v3/(?P<org>[^/]+)/(?P<project>[^/]+)/(?P<repo>[^/]+)",
    re.IGNORECASE,
)
# Word-bounded: a bare 401 would match inside an error code such as TF401444.
_AUTH_RE = re.compile(
    r"az (?:devops )?login|\btf400813\b|(?<![a-z0-9])40[13](?![0-9])|\bunauthorized\b"
    r"|\bauthentication (?:failed|required)\b|could not read username|permission denied"
)
_TOOL_RE = re.compile(r"az extension add|is not installed|misspelled or not recognized")


class ArgsError(Exception):
    """An argument failed its check. The script prints STOP: invalid-args."""


class StopError(Exception):
    """A step failed. The script prints ``STOP: <reason> <detail>`` and exits ``code``."""

    def __init__(self, reason: str, code: int, detail: str = "", output: str = "") -> None:
        super().__init__(detail)
        self.reason = reason
        self.code = code
        self.detail = detail
        self.output = output  # everything the failed command printed


class Parser(argparse.ArgumentParser):
    """An argparse parser that raises instead of printing usage and exiting."""

    def __init__(self, prog: str) -> None:
        super().__init__(prog=prog, allow_abbrev=False, add_help=False)
        self.add_argument("--output-format", choices=OUTPUT_FORMATS, default="auto")
        self.add_argument("--org", type=org_url, default=DEFAULT_ORG)
        self.add_argument("--project", type=project_name, default=DEFAULT_PROJECT)

    def error(self, message: str) -> NoReturn:
        raise ArgsError(message)


def org_url(value: str) -> str:
    if not _ORG_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(
            "org must be https://<org>.visualstudio.com or https://dev.azure.com/<org>"
        )
    return value.rstrip("/")


def project_name(value: str) -> str:
    if not _NAME_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(f"project must match {_NAME}")
    return value


def bounded_int(low: int, high: int) -> Callable[[str], int]:
    """Return an argparse type that accepts a plain integer from ``low`` to ``high``."""

    def check(value: str) -> int:
        if not re.fullmatch(r"[0-9]{1,10}", value) or not low <= int(value) <= high:
            raise argparse.ArgumentTypeError(f"expected an integer {low} to {high}")
        return int(value)

    return check


RUN_ID = bounded_int(1, 2_147_483_647)


@dataclass(frozen=True)
class Target:
    """The Azure DevOps repository that ``origin`` names, plus the checkout root."""

    org: str
    project: str
    repo: str
    root: Path

    @property
    def scope(self) -> list[str]:
        return [f"--organization={self.org}", f"--project={self.project}"]

    def run_url(self, run_id: int) -> str:
        return f"{self.org}/{quote(self.project)}/_build/results?buildId={run_id}"

    def pr_url(self, pr_id: int) -> str:
        return f"{self.org}/{quote(self.project)}/_git/{quote(self.repo)}/pullrequest/{pr_id}"

    def az(self, args: list[str]) -> Any:
        """Run ``az <args>`` and return its parsed JSON, or raise StopError."""
        outcome = run(["az", *args, "--output=json", "--only-show-errors"], AZ_CWD)
        if outcome.code != 0:
            raise stop_for(outcome)
        try:
            return json.loads(outcome.stdout or "null")
        except json.JSONDecodeError:
            raise StopError("ado-error", 3, "az returned output that is not JSON") from None

    def az_dict(self, args: list[str]) -> dict[str, Any]:
        """Run ``az <args>`` and return its JSON object, or raise StopError."""
        value = self.az(args)
        if not isinstance(value, dict):
            raise StopError("ado-error", 3, "az returned no JSON object")
        return value

    def git(self, *args: str, timeout: float = 120) -> Outcome:
        return git(self.root, *args, timeout=timeout)

    def head(self) -> str:
        """Return the commit id of HEAD, or raise StopError."""
        found = self.git("rev-parse", "--verify", "HEAD")
        if found.code != 0:
            raise StopError("not-a-repo", 2, error_line(found))
        return found.stdout.strip()

    def branch(self) -> str:
        """Return the current branch, or raise StopError for a detached HEAD."""
        name = self.git("branch", "--show-current").stdout.strip()
        if not name:
            raise StopError("detached-head", 1, "HEAD is not on a branch")
        return name


def git(cwd: Path, *args: str, timeout: float = 120) -> Outcome:
    return run(["git", *args], cwd, timeout)


def parse_remote(url: str) -> tuple[str, str, str] | None:
    """Return (org, project, repo) from an Azure DevOps clone URL, or None."""
    url = url.strip().removesuffix("/")
    match = _SSH_RE.fullmatch(url)
    if match:
        parts = [match.group("org"), match.group("project"), match.group("repo")]
    else:
        match = next((m for r in _REMOTE_RES if (m := r.fullmatch(url))), None)
        path = match.group("rest").split("/") if match else []
        if path and path[0].lower() == "defaultcollection":
            path = path[1:]
        if "_git" not in path or match is None:
            return None
        cut = path.index("_git")
        tail = [p for p in path[cut + 1 :] if p not in {"_optimized", "_full"}]
        if cut > 1 or len(tail) != 1:
            return None
        # A repository named after its project has the short form /_git/<repo>.
        parts = [match.group("org"), path[0] if cut else tail[0], tail[0]]
    names = [unquote(part) for part in parts]
    if not all(_NAME_RE.fullmatch(name) for name in names):
        return None
    return names[0], names[1], names[2]


def find_target(args: argparse.Namespace, cwd: Path) -> Target:
    """Return the repository ``origin`` names, or raise StopError when it is not the target."""
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top.code == MISSING_CODE:
        raise StopError("tool-missing", 2, "git not found")
    if top.code != 0 or not top.stdout.strip():
        raise StopError("not-a-repo", 2, error_line(top))
    root = Path(top.stdout.strip())
    found: set[tuple[str, str, str] | None] = set()
    for push in ([], ["--push"]):
        urls = git(root, "remote", "get-url", "--all", *push, "origin").stdout.split("\n")
        found.update(parse_remote(url) for url in urls if url.strip())
    if len(found) != 1 or None in found:
        raise StopError("not-azure-devops", 2, "origin is not one Azure DevOps repository")
    org, project, repo = next(target for target in found if target)
    wanted_org = next(name for name in _org_groups(args.org) if name)
    if org.lower() != wanted_org.lower() or project.lower() != args.project.lower():
        raise StopError(
            "target-mismatch",
            2,
            f"origin is org https://dev.azure.com/{org} project {project}; "
            f"the arguments name org {args.org} project {args.project}",
        )
    return Target(args.org, args.project, repo, root)


def _org_groups(url: str) -> tuple[str | None, ...]:
    match = _ORG_RE.fullmatch(url)
    return match.groups() if match else ()


def stop_for(outcome: Outcome) -> StopError:
    """Map a failed command to a declared STOP reason and its ADR-035 code."""
    detail = error_line(outcome)
    output = f"{outcome.stderr}\n{outcome.stdout}"
    if outcome.code == MISSING_CODE or _TOOL_RE.search(output.lower()):
        return StopError("tool-missing", 2, detail, output)
    if is_auth_failure(outcome):
        return StopError("auth-failed", 4, detail, output)
    return StopError("ado-error", 3, detail, output)


def is_auth_failure(outcome: Outcome) -> bool:
    return _AUTH_RE.search((outcome.stderr + outcome.stdout).lower()) is not None


def error_line(outcome: Outcome) -> str:
    """Return the first stderr line that holds text, or the exit code."""
    lines = (line.strip() for line in outcome.stderr.splitlines())
    return next((line for line in lines if line), f"exit {outcome.code}")


def _format_hint(argv: list[str]) -> str:
    """Return the requested format even when the rest of argv fails to parse."""
    hint = "auto"
    for index, value in enumerate(argv):
        if value.startswith("--output-format="):
            hint = value.split("=", 1)[1]
        elif value == "--output-format" and index + 1 < len(argv):
            hint = argv[index + 1]
    return hint if hint in OUTPUT_FORMATS else "auto"


Act = Callable[[argparse.Namespace, Target, Result], Result]


def build_result(
    argv: list[str], parser: Parser, reasons: frozenset[str], act: Act, cwd: Path | None = None
) -> Result:
    """Parse ``argv``, find the target, and run ``act``. Every failure is a STOP."""
    result = Result(parser.prog, reasons)
    try:
        args = parser.parse_args(argv)
        target = find_target(args, cwd or Path.cwd())
        result.root = target.root
        return act(args, target, result)
    except ArgsError as exc:
        return result.stop("invalid-args", 2, str(exc))
    except StopError as exc:
        return result.stop(exc.reason, exc.code, exc.detail)


def script_main(argv: list[str], parser: Parser, reasons: frozenset[str], act: Act) -> int:
    """Run one entry script and print its result lines."""
    return emit(build_result(argv, parser, reasons, act), _format_hint(argv))
