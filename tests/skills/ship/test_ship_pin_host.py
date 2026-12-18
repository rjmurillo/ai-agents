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


@pytest.mark.parametrize(("origin", "url", "outcome"), list(CASES.values()), ids=list(CASES))
def test_the_pr_url_host_must_be_the_origin_host(
    make_repo, fakes, scripts, capsys, origin, url, outcome
):
    repo = make_repo(origin)
    fakes.no_pr_github()
    _head(fakes, repo, url, url)
    fakes.rule("get_pr_checks", [], GREEN)
    code, lines = _pipeline(scripts, capsys)
    heads = [c for c in fakes.calls("gh") if c[1:4] == ["pr", "view", "41"]]
    if outcome == RUNS:
        assert code == 0, lines
        assert values(lines, "CHECK")[0].startswith("pipeline=PASS pr=41"), lines
        # The URL host passed the pin, so the helper and the second read use it.
        host = url.split("/")[2].lower()
        assert _env_calls(fakes, "get_pr_checks") == [host]
        assert heads[1][4:6] == ["--repo", f"{host}/{'/'.join(url.split('/')[3:5])}"]
        return
    assert code == 3, lines
    assert lines[-1].startswith("STOP: checks-query-failed"), lines
    assert not fakes.calls("get_pr_checks")
    assert len(heads) == (1 if outcome == HALTS else 0)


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
