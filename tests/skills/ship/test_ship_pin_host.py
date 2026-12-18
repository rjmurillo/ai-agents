"""Issue #7786: the pipeline check pins the GitHub host before it trusts a PR URL.

The host comes from the origin remote, which ``ship_detect`` already parsed. A PR
URL that ``gh`` returns on any other host halts with ``checks-query-failed``
before the checks helper runs, so no authenticated call reaches that host.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NamedTuple, TypeVar
from urllib.parse import urlsplit

import pytest

from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import invoke, values
from tests.skills.ship.test_ship_devin_findings import _env_calls

if TYPE_CHECKING:
    from collections.abc import Callable

EXIT_OK = 0
EXIT_EXTERNAL = 3
STOPPED = "STOP: checks-query-failed"
PASSED = "pipeline=PASS pr=41"
T = TypeVar("T")


class Seen(NamedTuple):
    """What one pipeline run did."""

    code: int
    passed: bool
    stopped: bool
    helper_hosts: list[str | None]
    head_repos: list[str | None]
    last: str = ""


GITHUB_ORIGIN = "https://github.com/o/r.git"

RUNS, HALTS, HALTS_FIRST = "runs", "halts", "halts-before-any-read"

# Each case: origin remote URL, PR URL that gh returns, and the outcome. HALTS stops after
# the first head read; HALTS_FIRST stops before it, because origin names no GitHub host.
CASES = {
    "other-host": ("https://github.com/o/r.git", "https://evil.example/o/r/pull/41", HALTS),
    "suffix-look-alike": (
        "https://github.com/o/r.git",
        "https://github.com.evil.example/o/r/pull/41",
        HALTS,
    ),
    "prefix-look-alike": (GITHUB_ORIGIN, "https://evilgithub.com/o/r/pull/41", HALTS),
    "subdomain": ("https://github.com/o/r.git", "https://api.github.com/o/r/pull/41", HALTS),
    "enterprise-origin-public-url": (
        "https://ghe.example.com/o/r.git",
        "https://github.com/o/r/pull/41",
        HALTS,
    ),
    "public-origin-enterprise-url": (
        "git@github.com:o/r.git",
        "https://ghe.example.com/o/r/pull/41",
        HALTS,
    ),
    "ssh-alias-origin": ("git@work-gh:o/r.git", "https://github.com/o/r/pull/41", HALTS_FIRST),
    "ssh-alias-origin-alias-url": (
        "git@work-gh:o/r.git",
        "https://work-gh/o/r/pull/41",
        HALTS_FIRST,
    ),
    "enterprise-ssh-prefix-not-stripped": (
        "git@ssh.ghe.example.com:o/r.git",
        "https://ghe.example.com/o/r/pull/41",
        HALTS,
    ),
    "same-host": ("https://github.com/o/r.git", "https://github.com/o/r/pull/41", RUNS),
    "same-host-case-variant": (GITHUB_ORIGIN, "https://GitHub.COM/o/r/pull/41", RUNS),
    "same-host-fork": ("https://github.com/me/fork.git", "https://github.com/up/r/pull/41", RUNS),
    "scp-origin": ("git@github.com:o/r.git", "https://github.com/o/r/pull/41", RUNS),
    "port-443-ssh-origin": (
        "ssh://git@ssh.github.com:443/o/r.git",
        "https://github.com/o/r/pull/41",
        RUNS,
    ),
    "enterprise-same-host": (
        "https://ghe.example.com/o/r.git",
        "https://ghe.example.com/o/r/pull/41",
        RUNS,
    ),
    "enterprise-ssh-prefix-same-host": (
        "git@ssh.ghe.example.com:o/r.git",
        "https://ssh.ghe.example.com/o/r/pull/41",
        RUNS,
    ),
}


def _check(actual: T, expected: T, what: str) -> None:
    """Fail the test with both values when ``actual`` differs from ``expected``."""
    if actual != expected:
        pytest.fail(f"{what}: expected {expected!r}, got {actual!r}")


def _repo_arg(call: list[str]) -> str | None:
    """Return the ``--repo`` value of one logged ``gh pr view`` call, or None.

    Returns:
        The value after ``--repo``, or None when the call has no ``--repo``.
    """
    return call[call.index("--repo") + 1] if "--repo" in call else None


@pytest.fixture
def run_pipeline(make_repo, fakes, scripts, capsys) -> Callable[..., Seen]:
    """Run the pipeline check on PR 41 for one origin and the URLs gh returns in turn.

    Returns:
        A function of the origin and the URLs that returns what the run did.
    """

    def run(origin: str, *urls: str) -> Seen:
        repo = make_repo(origin)
        fakes.no_pr_github()
        head = {
            "headRefName": git(repo, "branch", "--show-current"),
            "headRefOid": git(repo, "rev-parse", "HEAD"),
        }
        replies = [{"stdout": json.dumps({**head, "url": url})} for url in urls]
        fakes.rule("gh", ["pr", "view", "41"], *replies)
        fakes.rule(
            "get_pr_checks",
            [],
            {"stdout": json.dumps({"Data": {"RequiredState": "SUCCESS", "AllPassing": True}})},
        )
        code, lines = invoke(scripts[2], ["--check", "pipeline", "--pr", "41"], capsys)
        checks = values(lines, "CHECK")
        heads = [c for c in fakes.calls("gh") if c[1:4] == ["pr", "view", "41"]]
        return Seen(
            code=code,
            passed=bool(checks) and checks[0].startswith(PASSED),
            stopped=bool(lines) and lines[-1].startswith(STOPPED),
            helper_hosts=_env_calls(fakes, "get_pr_checks"),
            head_repos=[_repo_arg(call) for call in heads],
            last=lines[-1] if lines else "",
        )

    return run


def _expected(url: str, outcome: str) -> Seen:
    """What a run must do for ``outcome``.

    Returns:
        The run record, with an empty ``last`` line.
    """
    if outcome != RUNS:
        reads = 1 if outcome == HALTS else 0
        return Seen(
            EXIT_EXTERNAL, passed=False, stopped=True, helper_hosts=[], head_repos=[None] * reads
        )
    parts = urlsplit(url)
    host = parts.hostname or ""
    _, owner, name, *_ = parts.path.split("/")
    return Seen(
        EXIT_OK,
        passed=True,
        stopped=False,
        helper_hosts=[host],
        head_repos=[None, f"{host}/{owner}/{name}"],
    )


@pytest.mark.parametrize(("origin", "url", "outcome"), list(CASES.values()), ids=list(CASES))
def test_the_pr_url_host_must_be_the_origin_host(run_pipeline, origin, url, outcome):
    seen = run_pipeline(origin, url, url)._replace(last="")
    _check(seen, _expected(url, outcome), f"{origin} -> {url}")


@pytest.mark.parametrize(
    ("origin", "url", "pinned"),
    [
        ("https://github.com/o/r.git", "https://GitHub.COM/o/r/pull/41", "github.com"),
        ("ssh://git@ssh.github.com:443/o/r.git", "https://github.com/o/r/pull/41", "github.com"),
        (
            "https://GHE.example.com/o/r.git",
            "https://ghe.example.com/o/r/pull/41",
            "ghe.example.com",
        ),
    ],
)
def test_the_checks_helper_reads_the_pinned_host(run_pipeline, origin, url, pinned):
    seen = run_pipeline(origin, url, url)
    _check((seen.code, seen.helper_hosts), (EXIT_OK, [pinned]), "exit code and GH_HOST")


def test_a_second_read_on_another_host_halts(run_pipeline):
    seen = run_pipeline(
        "https://github.com/o/r.git",
        "https://github.com/o/r/pull/41",
        "https://evil.example/o/r/pull/41",
    )
    last = seen.last
    observed = (seen.code, seen.stopped, "evil.example" in last, "github.com" in last)
    _check(observed, (EXIT_EXTERNAL, True, True, True), f"second read halt: {last}")
