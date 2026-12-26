#!/usr/bin/env python3
"""Tests for update_pr_description.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

import fake_cli as fc
import pytest
import update_pr_description as up
from pv_support import (
    BRANCH,
    OLD,
    REPO,
    Checkout,
    all_of,
    check_envelope,
    check_next,
    check_protocol,
    check_stop,
    expect_in,
    values,
)

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from fake_cli import Json
    from pv_protocol import Result

URL = "https://dev.azure.com/contoso/Fabrikam%20Fiber/_build/results?buildId=7"
EMPTY: Json = {}
BODY = "## Summary\nx\n\n## Validation\n- [ ] PR build: [link]\n- [ ] Buddy build: [link]\n"
BLOCK = f"{up.MARK_START}\n- [x] PR build: {URL} (succeeded)\n{up.MARK_END}"
ARGS = ("--pr-id", "41", "--run", "pr=7")


def _az(repo: Checkout, *bodies: str | None, run: Json = EMPTY, pr: Json = EMPTY) -> None:
    base = {"sourceRefName": f"refs/heads/{BRANCH}", "repository": {"name": REPO}, **pr}
    shown = {"status": "completed", "result": "succeeded", "sourceVersion": repo.head}
    release = {"definition": {"name": f"{REPO}-Buddy-Release"}}
    build = {"definition": {"name": f"{REPO}-PR"}}
    repo.az(
        fc.rule("runs", "show", "--id=9", responses=[fc.ok(shown | release | run)]),
        fc.rule("runs", "show", responses=[fc.ok(shown | build | run)]),
        fc.rule(
            "repos", "pr", "show", responses=[fc.ok(base | {"description": b}) for b in bodies]
        ),
        fc.rule("repos", "pr", "update", responses=[fc.ok({"pullRequestId": 41})]),
    )


def _update(repo: Checkout, *argv: str) -> Result:
    return repo.call(up, "update", *(argv or ARGS))


def test_rewrite_ticks_the_line_and_adds_the_block() -> None:
    after = up.rewrite(BODY + "\n## Notes\nkeep\n", {"pr": URL})
    expect_equal(
        after,
        f"## Summary\nx\n\n## Validation\n- [x] PR build: {URL}\n- [ ] Buddy build: [link]\n\n"
        f"{BLOCK}\n\n## Notes\nkeep",
    )


@pytest.mark.parametrize(
    ("body", "want"),
    [
        ("", f"## Validation\n\n{BLOCK}"),
        ("## Summary\nx", f"## Summary\nx\n\n## Validation\n\n{BLOCK}"),
        (
            f"## validation\n{up.MARK_START}\nold\n{up.MARK_END}\nkeep",
            f"## validation\nkeep\n\n{BLOCK}",
        ),
        # An unclosed mark must not swallow what the user wrote after it.
        (f"## Validation\n{up.MARK_START}\nkeep", f"## Validation\nkeep\n\n{BLOCK}"),
        (f"## Validation\n{up.MARK_END}\nkeep\n{up.MARK_START}", f"## Validation\nkeep\n\n{BLOCK}"),
        # A line that also names a pipeline that did not run stays open.
        (
            "## Validation\n- [ ] PR build and buddy release",
            f"## Validation\n- [ ] PR build and buddy release\n\n{BLOCK}",
        ),
    ],
)
def test_rewrite_edges(body: str, want: str) -> None:
    expect_equal(up.rewrite(body, {"pr": URL}), want)
    expect_equal(up.rewrite(want, {"pr": URL}), want)


def test_writes_and_reads_back(repo: Checkout) -> None:
    after = up.rewrite(BODY, {"pr": URL})
    # Azure DevOps can return CRLF line ends and drop a final line break.
    _az(repo, BODY.replace("\n", "\r\n"), after.replace("\n", "\r\n") + "\r\n")
    result = _update(repo)
    check_next(result, "report")
    expect_equal(values(result)["UPDATED"], "yes")
    (call,) = repo.calls("repos", "pr", "update")
    expect_equal(
        call[3:6],
        [
            "--id=41",
            "--organization=https://dev.azure.com/contoso",
            f"--description={after}",
        ],
    )


def test_an_unchanged_description_is_not_written(repo: Checkout) -> None:
    _az(repo, up.rewrite(BODY, {"pr": URL}))
    expect_equal(values(_update(repo))["UPDATED"], "no-change")
    expect_equal(repo.calls("repos", "pr", "update"), [])


@pytest.mark.parametrize(
    "run", [{"result": "failed"}, {"status": "inProgress"}, {"sourceVersion": OLD}]
)
def test_a_run_that_did_not_pass_on_head_blocks_the_write(repo: Checkout, run: Json) -> None:
    _az(repo, BODY, run=run)
    detail = check_stop(_update(repo, *ARGS, "--run", "buddy-build=8"), "run-not-succeeded", 1)
    # One STOP names every stale run, so one recovery pass is enough.
    expect_in("pr run 7", detail)
    expect_in("buddy-build run 8", detail)
    expect_equal(repo.calls("repos"), [])


@pytest.mark.parametrize(
    "pr",
    [
        {"sourceRefName": "refs/heads/other"},
        {"repository": {"name": "Other"}},
        {"repository": None},
        {"forkSource": {"name": "refs/heads/x"}},
    ],
)
def test_the_pr_of_another_branch_is_not_written(repo: Checkout, pr: Json) -> None:
    _az(repo, BODY, pr=pr)
    check_stop(_update(repo), "pr-mismatch", 1)
    expect_equal(repo.calls("repos", "pr", "update"), [])


def test_a_readback_that_differs_stops(repo: Checkout) -> None:
    _az(repo, BODY, "@/tmp/body")
    check_stop(_update(repo), "readback-mismatch", 3)


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("x" * 3990, "description-too-long"),
        ("@/etc/passwd", "description-unsafe"),
    ],
)
def test_a_description_that_cannot_be_written_safely(
    repo: Checkout, body: str, reason: str
) -> None:
    _az(repo, body)
    check_stop(_update(repo), reason, 1)
    expect_equal(repo.calls("repos", "pr", "update"), [])


def test_a_description_with_a_leading_dash_stays_a_value(repo: Checkout) -> None:
    _az(repo, "--status=abandoned", up.rewrite("--status=abandoned", {"pr": URL}))
    expect_equal(_update(repo).exit_code, 0)
    (call,) = repo.calls("repos", "pr", "update")
    expect(
        any(part.startswith("--description=--status=abandoned") for part in call),
        "the description is no single value",
    )


@pytest.mark.parametrize(
    "argv",
    [
        ("--pr-id", "41"),
        ("--pr-id", "x", "--run", "pr=7"),
        ("--pr-id", "41", "--run", "official=7"),
        ("--pr-id", "41", "--run", "pr"),
        ("--pr-id", "41", "--run", "pr=-7"),
        ("--pr-id", "41", "--run", "pr=7", "--run", "pr=8"),
    ],
)
def test_bad_arguments_stop(repo: Checkout, argv: tuple[str, ...]) -> None:
    _az(repo, BODY)
    check_stop(_update(repo, *argv), "invalid-args", 2)
    expect_equal(repo.calls(), [])


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated(repo: Checkout, fmt: str) -> None:
    _az(repo, up.rewrite(BODY, {"pr": URL}))
    done = repo.script(up.SCRIPT, *ARGS, "--output-format", fmt)
    expect_equal((done.code, done.stderr), (0, ""))
    if fmt == "human":
        expect_equal(check_protocol(done.stdout, 0), "NEXT: report")
    else:
        expect_equal(check_envelope(done.stdout, 0)["RUN"], "pr 7 completed/succeeded")


def test_runs_print_in_pipeline_order(repo: Checkout) -> None:
    _az(repo, BODY, "x")
    result = _update(repo, "--pr-id", "41", "--run", "buddy-release=9", "--run", "pr=7")
    expect_equal([row.split()[0] for row in all_of(result, "RUN")], ["pr", "buddy-release"])


def test_links_of_an_earlier_session_are_replaced_or_unticked() -> None:
    old = URL.replace("buildId=7", "buildId=1")
    body = f"## Validation\n- [x] PR build: {old}\n- [x] Buddy build: {old}\n- [x] PR build by hand"
    after = up.rewrite(body, {"pr": URL})
    expect_equal(
        after,
        f"## Validation\n- [x] PR build: {URL}\n- [ ] Buddy build: {old}\n"
        f"- [x] PR build by hand\n\n{BLOCK}",
    )
    expect_equal(up.rewrite(after, {"pr": URL}), after)


@pytest.mark.parametrize(
    "line",
    [
        # A sign-off is a claim of its author, whatever pipeline it names.
        "- [ ] I checked the PR build by hand on a test ring",
        "- [ ] On-call signed off before the PR build is promoted",
        "- [ ] On-call signed off the PR build: [link]",
        "- [ ] PR build signed off by on-call: [link]",
        "- [ ] PR build (approved by the release owner): [link]",
        # Text that is no checklist item keeps its history.
        "Last failure: PR build https://dev.azure.com/c/p/_build/results?buildId=1",
        "- [ ] PR build: [link](https://example.com/log)",
        "- [ ] PR build \u274c",
        f"- [ ] PR build: [approved by the release owner]({URL})",
    ],
)
def test_a_line_that_says_more_than_the_result_stays(line: str) -> None:
    expect_equal(up.tick(line, {"pr": URL}), line)


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ("- [ ] PR build", "- [x] PR build"),
        ("* [ ] **PR pipeline** passed", "* [x] **PR pipeline** passed"),
        ("- [ ] Azure DevOps PR build: [link]", f"- [x] Azure DevOps PR build: {URL}"),
        (
            "- [x] PR build: https://x.y/p/_build/results?buildId=1&view=logs",
            f"- [x] PR build: {URL}",
        ),
        ("- [ ] **PR build**: [link]", f"- [x] **PR build**: {URL}"),
        (
            "- [x] **PR build: https://x.y/p/_build/results?buildId=1&view=results**",
            f"- [x] **PR build: {URL}**",
        ),
        (
            "- [x] PR build: [link](https://x.y/p/_build/results?buildId=1)",
            f"- [x] PR build: [link]({URL})",
        ),
        (
            "- [x] PR build: [run 1](https://x.y/p/_build/results?buildId=1)",
            f"- [x] PR build: {URL}",
        ),
        ("- [ ] PR build \u2705", "- [x] PR build \u2705"),
    ],
)
def test_a_result_line_is_ticked_once(line: str, want: str) -> None:
    expect_equal(up.tick(line, {"pr": URL}), want)
    expect_equal(up.tick(want, {"pr": URL}), want)


def test_a_line_with_two_pipelines_keeps_its_placeholders() -> None:
    line = "- [ ] PR build [link], Buddy build [link]"
    ticked = up.tick(line, {"pr": URL, "buddy-build": URL.replace("=7", "=8")})
    expect_equal(ticked, line.replace("[ ]", "[x]"))


def test_a_line_with_two_pipelines_and_an_old_run_link_is_not_ticked() -> None:
    urls = {"pr": URL, "buddy-build": URL.replace("=7", "=8")}
    line = f"- [ ] PR build and Buddy build: {URL.replace('=7', '=1')}"
    expect_equal(up.tick(line, urls), line)
    expect_equal(up.tick(line.replace("[ ]", "[x]"), urls), line)


@pytest.mark.parametrize("old", ["https://x.y/p/_build/results?buildId=1", "[run 1]({})", ""])
def test_only_a_line_with_a_run_link_loses_its_tick(old: str) -> None:
    link = old.format("https://x.y/p/_build/results?buildId=1")
    line = f"- [x] Buddy release {link}"
    expect_equal(up.tick(line, {"pr": URL}), line.replace("[x]", "[ ]") if old else line)


@pytest.mark.parametrize("name", [f"{REPO}-Buddy-Release", f"{REPO}-Official", None])
def test_a_run_of_another_pipeline_type_is_not_recorded(repo: Checkout, name: str | None) -> None:
    _az(repo, BODY, run={"definition": {"name": name}})
    expect_in(f"is a run of {name}", check_stop(_update(repo), "run-not-succeeded", 1))
    expect_equal(repo.calls("repos"), [])


def test_a_sign_off_keeps_its_tick_when_the_pipeline_did_not_pass() -> None:
    line = f"- [x] On-call signed off the Buddy build {URL}"
    expect_equal(up.tick(line, {"pr": URL}), line)


def test_a_description_of_exactly_the_limit_is_accepted() -> None:
    up.check_writable("x" * up.MAX_DESCRIPTION_CHARS)
