"""Issue #7786: the pipeline check pins the GitHub host before it trusts a PR URL.

The host comes from the origin remote, which ``ship_detect`` already parsed. A PR
URL that ``gh`` returns on any other host halts with ``checks-query-failed``
before the checks helper runs, so no authenticated call reaches that host.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import invoke, values

GITHUB_ORIGIN = "https://github.com/o/r.git"
GREEN = {"stdout": json.dumps({"Data": {"RequiredState": "SUCCESS", "AllPassing": True}}) + "\n"}

# Each case: origin remote URL, PR URL that gh returns, and whether the check may run.
# The case names form the metric recorded in the PR: every case must reach its verdict.
CASES = {
    "other-host": ("https://github.com/o/r.git", "https://evil.example/o/r/pull/41", False),
    "suffix-look-alike": (
        "https://github.com/o/r.git",
        "https://github.com.evil.example/o/r/pull/41",
        False,
    ),
    "prefix-look-alike": (GITHUB_ORIGIN, "https://evilgithub.com/o/r/pull/41", False),
    "subdomain": ("https://github.com/o/r.git", "https://api.github.com/o/r/pull/41", False),
    "enterprise-origin-public-url": (
        "https://ghe.example.com/o/r.git",
        "https://github.com/o/r/pull/41",
        False,
    ),
    "public-origin-enterprise-url": (
        "git@github.com:o/r.git",
        "https://ghe.example.com/o/r/pull/41",
        False,
    ),
    "ssh-alias-origin": ("git@work-gh:o/r.git", "https://github.com/o/r/pull/41", False),
    "same-host": ("https://github.com/o/r.git", "https://github.com/o/r/pull/41", True),
    "same-host-case-variant": (GITHUB_ORIGIN, "https://GitHub.COM/o/r/pull/41", True),
    "same-host-fork": ("https://github.com/me/fork.git", "https://github.com/up/r/pull/41", True),
    "scp-origin": ("git@github.com:o/r.git", "https://github.com/o/r/pull/41", True),
    "port-443-ssh-origin": (
        "ssh://git@ssh.github.com:443/o/r.git",
        "https://github.com/o/r/pull/41",
        True,
    ),
    "enterprise-same-host": (
        "https://ghe.example.com/o/r.git",
        "https://ghe.example.com/o/r/pull/41",
        True,
    ),
}


def _env_calls(fakes, prog: str) -> list[str | None]:
    """Return the GH_HOST each call of ``prog`` saw."""
    path = Path(f"{fakes.log}.env")
    if not path.exists():
        return []
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return [entry[1] for entry in entries if entry[0] == prog]


def _head(fakes, repo: Path, *urls: str) -> None:
    """Answer each ``gh pr view 41`` read in turn with the head and one URL."""
    replies = [
        {
            "stdout": json.dumps(
                {
                    "headRefName": git(repo, "branch", "--show-current"),
                    "headRefOid": git(repo, "rev-parse", "HEAD"),
                    "url": url,
                }
            )
        }
        for url in urls
    ]
    fakes.rule("gh", ["pr", "view", "41"], *replies)


def _pipeline(scripts, capsys):
    return invoke(scripts[2], ["--check", "pipeline", "--pr", "41"], capsys)


@pytest.mark.parametrize(("origin", "url", "runs"), list(CASES.values()), ids=list(CASES))
def test_the_pr_url_host_must_be_the_origin_host(
    make_repo, fakes, scripts, capsys, origin, url, runs
):
    repo = make_repo(origin)
    fakes.no_pr_github()
    _head(fakes, repo, url, url)
    fakes.rule("get_pr_checks", [], GREEN)
    code, lines = _pipeline(scripts, capsys)
    if runs:
        assert code == 0, lines
        assert values(lines, "CHECK")[0].startswith("pipeline=PASS pr=41"), lines
        hosts = _env_calls(fakes, "get_pr_checks")
        assert len(hosts) == 1
        # The helper and the second read use the pinned host, never the URL spelling.
        assert hosts[0] == hosts[0].lower()
        heads = [c for c in fakes.calls("gh") if c[1:4] == ["pr", "view", "41"]]
        assert heads[1][4:6] == ["--repo", f"{hosts[0]}/{'/'.join(url.split('/')[3:5])}"]
    else:
        assert code == 3, lines
        assert lines[-1].startswith("STOP: checks-query-failed"), lines
        assert not fakes.calls("get_pr_checks")
        assert len([c for c in fakes.calls("gh") if c[1:4] == ["pr", "view", "41"]]) == 1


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
def test_the_checks_helper_reads_the_pinned_host(
    make_repo, fakes, scripts, capsys, origin, url, pinned
):
    repo = make_repo(origin)
    fakes.no_pr_github()
    _head(fakes, repo, url, url)
    fakes.rule("get_pr_checks", [], GREEN)
    code, lines = _pipeline(scripts, capsys)
    assert code == 0, lines
    assert _env_calls(fakes, "get_pr_checks") == [pinned]


def test_a_second_read_on_another_host_halts(make_repo, fakes, scripts, capsys):
    repo = make_repo("https://github.com/o/r.git")
    fakes.no_pr_github()
    _head(fakes, repo, "https://github.com/o/r/pull/41", "https://evil.example/o/r/pull/41")
    fakes.rule("get_pr_checks", [], GREEN)
    code, lines = _pipeline(scripts, capsys)
    assert code == 3, lines
    assert lines[-1].startswith("STOP: checks-query-failed"), lines
    assert "evil.example" in lines[-1]
    assert "github.com" in lines[-1]
