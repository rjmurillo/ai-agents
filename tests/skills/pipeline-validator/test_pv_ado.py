#!/usr/bin/env python3
"""Tests for the Azure DevOps target checks and failure mapping."""

from __future__ import annotations

import argparse
from pathlib import Path

import detect_pipeline_context as detect
import pv_ado as ado
import pytest
from pv_exec import MISSING_CODE, Outcome
from pv_support import ORIGIN, REPO, Checkout, check_stop, expect_in, git

from tests.lib.expectations import expect_equal

WANT = ("contoso", "Fabrikam Fiber", REPO)


@pytest.mark.parametrize(
    "url",
    [
        ORIGIN,
        f"ssh://git@ssh.dev.azure.com/v3/contoso/Fabrikam%20Fiber/{REPO}",
        f"ssh://git@ssh.dev.azure.com:22/v3/contoso/Fabrikam%20Fiber/{REPO}",
        f"contoso@vs-ssh.visualstudio.com:v3/contoso/Fabrikam%20Fiber/{REPO}",
        f"https://dev.azure.com/contoso/Fabrikam%20Fiber/_git/{REPO}",
        f"https://contoso:p%40ss@dev.azure.com/contoso/Fabrikam%20Fiber/_git/{REPO}",
        f"https://contoso@dev.azure.com/contoso/Fabrikam%20Fiber/_git/{REPO}/",
        f"https://contoso.visualstudio.com/Fabrikam%20Fiber/_git/{REPO}",
        f"https://contoso.visualstudio.com/DefaultCollection/Fabrikam%20Fiber/_git/{REPO}",
        f"https://contoso.visualstudio.com/Fabrikam%20Fiber/_git/_optimized/{REPO}",
    ],
)
def test_parse_remote_reads_each_clone_form(url: str) -> None:
    expect_equal(ado.parse_remote(url), WANT)


def test_parse_remote_reads_the_short_form() -> None:
    expect_equal(
        ado.parse_remote("https://contoso.visualstudio.com/_git/Shop"),
        (
            "contoso",
            "Shop",
            "Shop",
        ),
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/contoso/shop.git",
        "http://dev.azure.com/contoso/p/_git/r",
        "ext::sh -c whoami",
        "file:///srv/dev.azure.com/contoso/p/_git/r",
        "/srv/git/r",
        "https://dev.azure.com.evil.test/contoso/p/_git/r",
        "https://evil.test/?dev.azure.com/contoso/p/_git/r",
        "https://evil.test#@dev.azure.com/contoso/p/_git/r",
        "https://evil.test?@dev.azure.com/contoso/p/_git/r",
        "https://evil.test\\@dev.azure.com/contoso/p/_git/r",
        "https://evil.test\n@dev.azure.com/contoso/p/_git/r",
        "https://evil.test#@contoso.visualstudio.com/p/_git/r",
        "https://dev.azure.com/contoso/p/r",
        "https://dev.azure.com/contoso/a/b/_git/r",
        "https://dev.azure.com/contoso/p/_git/r/extra",
        "https://dev.azure.com/contoso/p/_git/%2D%2Dupload-pack",
        "https://dev.azure.com/contoso/p/_git/a%2Fb",
        "https://dev.azure.com/contoso/p/_git/",
        "",
    ],
)
def test_parse_remote_refuses_everything_else(url: str) -> None:
    expect_equal(ado.parse_remote(url), None)


def test_origin_must_be_azure_devops(repo: Checkout) -> None:
    git(repo.root, "remote", "set-url", "origin", "https://github.com/contoso/shop.git")
    check_stop(repo.call(detect, "detect"), "not-azure-devops", 2)
    git(repo.root, "remote", "remove", "origin")
    check_stop(repo.call(detect, "detect"), "not-azure-devops", 2)


def test_a_push_url_that_differs_stops(repo: Checkout) -> None:
    git(repo.root, "remote", "set-url", "--push", "origin", ORIGIN + "-fork")
    check_stop(repo.call(detect, "detect"), "not-azure-devops", 2)


@pytest.mark.parametrize("argv", [("--org", "https://dev.azure.com/other"), ("--project", "Other")])
def test_a_target_other_than_origin_stops_before_az(repo: Checkout, argv: tuple[str, str]) -> None:
    repo.az()
    detail = check_stop(repo.call(detect, "detect", *argv), "target-mismatch", 2)
    expect_in("org https://dev.azure.com/contoso project Fabrikam Fiber", detail)
    expect_equal(repo.calls(), [])


def test_the_visualstudio_org_url_names_the_same_org(repo: Checkout) -> None:
    repo.az()
    result = repo.call(detect, "detect", "--org", "https://CONTOSO.visualstudio.com/")
    expect_equal(dict(result.lines)["REPO"], REPO)


@pytest.mark.parametrize(
    "argv",
    [
        ("--org", "http://dev.azure.com/contoso"),
        ("--org", "https://evil.test/dev.azure.com/contoso"),
        ("--org", "https://dev.azure.com/contoso/extra"),
        ("--project", "-p"),
        ("--project", "a/b"),
        ("--proj", "x"),
        ("--unknown", "x"),
        ("--output-format", "xml"),
    ],
)
def test_bad_shared_arguments_stop(repo: Checkout, argv: tuple[str, str]) -> None:
    repo.az()
    check_stop(repo.call(detect, "detect", *argv), "invalid-args", 2)
    expect_equal(repo.calls(), [])


def test_outside_a_repository_and_on_a_detached_head(repo: Checkout) -> None:
    parser = ado.Parser("x.py")
    outside = ado.build_result([], parser, detect.REASONS, detect.detect, repo.root.parent)
    check_stop(outside, "not-a-repo", 2)
    git(repo.root, "checkout", "-q", "--detach")
    check_stop(repo.call(detect, "detect"), "detached-head", 1)


def test_a_repository_with_no_commit_stops(repo: Checkout) -> None:
    git(repo.root, "checkout", "-q", "--orphan", "empty")
    check_stop(repo.call(detect, "detect"), "not-a-repo", 2)


def test_missing_git_is_tool_missing(repo: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(repo.bin_dir))
    check_stop(repo.call(detect, "detect"), "tool-missing", 2)


@pytest.mark.parametrize(
    ("code", "stderr", "reason", "exit_code"),
    [
        (MISSING_CODE, "az: not found", "tool-missing", 2),
        (2, "ERROR: 'repos' is misspelled or not recognized by the system.", "tool-missing", 2),
        (1, "ERROR: run az extension add --name azure-devops", "tool-missing", 2),
        (1, "ERROR: Please run 'az login' to setup account.", "auth-failed", 4),
        (1, "ERROR: TF400813: The user is not authorized", "auth-failed", 4),
        (1, "HTTP 403 Forbidden", "auth-failed", 4),
        (1, "The requested resource requires user authentication: https://x", "auth-failed", 4),
        (1, "ERROR: TF401444: queue failed", "ado-error", 3),
        (124, "az: timed out after 120s", "ado-error", 3),
        (1, "", "ado-error", 3),
    ],
)
def test_failure_mapping(code: int, stderr: str, reason: str, exit_code: int) -> None:
    error = ado.failure(Outcome(code, "", stderr))
    expect_equal((error.reason, error.code), (reason, exit_code))
    expect_equal(error.detail, stderr or f"exit {code}")


@pytest.mark.parametrize("raw", ["0", "11", "-1", "1.0", "x", "", "\u0661", "99999999999"])
def test_bounded_int_refuses(raw: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        ado.bounded_int(1, 10)(raw)


@pytest.mark.parametrize(
    ("argv", "want"),
    [
        (["--output-format", "human"], "human"),
        (["--output-format=json"], "json"),
        (["--output-format", "xml"], "auto"),
        (["--output-format"], "auto"),
        ([], "auto"),
    ],
)
def test_format_hint(argv: list[str], want: str) -> None:
    expect_equal(ado.format_hint(argv), want)


def test_az_never_runs_from_the_checkout(repo: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    # "python -m azure.cli" would import a planted azure/ package from its working directory.
    seen: list[Path] = []

    def spy(_argv: list[str], cwd: Path, _timeout: float = 0) -> Outcome:
        seen.append(cwd)
        return Outcome(0, "{}", "")

    monkeypatch.setattr(ado, "run", spy)
    monkeypatch.chdir(repo.root)
    ado.az(["x"])
    expect_equal(seen, [Path(ado.__file__).resolve().parent])


@pytest.mark.parametrize("noise", ["lint: permission denied", "x is not installed"])
def test_output_of_a_stopped_command_does_not_name_the_cause(noise: str) -> None:
    error = ado.failure(Outcome(124, "", f"git: timed out after 500s\n{noise}"))
    expect_equal((error.reason, error.detail), ("ado-error", "git: timed out after 500s"))
