"""Tests for update_pr_description.py."""

from __future__ import annotations

from typing import Any

import _fake_cli as fc
import pytest
import update_pr_description as up
from _pv_support import (
    BRANCH,
    OLD,
    REPO,
    Checkout,
    all_of,
    assert_envelope,
    assert_protocol,
    assert_stop,
    values,
)

URL = "https://dev.azure.com/contoso/Fabrikam%20Fiber/_build/results?buildId=7"
BODY = "## Summary\nx\n\n## Validation\n- [ ] PR build: [link]\n- [ ] Buddy build: [link]\n"
BLOCK = f"{up.MARK_START}\n- [x] PR build: {URL} (succeeded)\n{up.MARK_END}"
ARGS = ("--pr-id", "41", "--run", "pr=7")


def _az(repo: Checkout, *bodies: str | None, run: Any = None, pr: Any = None) -> None:
    base = {"sourceRefName": f"refs/heads/{BRANCH}", "repository": {"name": REPO}, **(pr or {})}
    shown = {"status": "completed", "result": "succeeded", "sourceVersion": repo.head}
    repo.az(
        fc.rule("pipelines", "runs", "show", responses=[fc.ok(shown | (run or {}))]),
        fc.rule(
            "repos", "pr", "show", responses=[fc.ok(base | {"description": b}) for b in bodies]
        ),
        fc.rule("repos", "pr", "update", responses=[fc.ok({"pullRequestId": 41})]),
    )


def _update(repo: Checkout, *argv: str) -> Any:
    return repo.call(up, "update", *(argv or ARGS))


def test_rewrite_ticks_the_line_and_adds_the_block() -> None:
    after = up.rewrite(BODY + "\n## Notes\nkeep\n", {"pr": URL})
    assert after == (
        f"## Summary\nx\n\n## Validation\n- [x] PR build: {URL}\n- [ ] Buddy build: [link]\n\n"
        f"{BLOCK}\n\n## Notes\nkeep"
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
    assert up.rewrite(body, {"pr": URL}) == want
    assert up.rewrite(want, {"pr": URL}) == want


def test_writes_and_reads_back(repo: Checkout) -> None:
    after = up.rewrite(BODY, {"pr": URL})
    # Azure DevOps can return CRLF line ends and drop a final line break.
    _az(repo, BODY.replace("\n", "\r\n"), after.replace("\n", "\r\n") + "\r\n")
    result = _update(repo)
    assert result.terminal == ("NEXT", "report") and values(result)["UPDATED"] == "yes"
    (call,) = repo.calls("repos", "pr", "update")
    assert call[3:6] == [
        "--id=41",
        "--organization=https://dev.azure.com/contoso",
        f"--description={after}",
    ]


def test_an_unchanged_description_is_not_written(repo: Checkout) -> None:
    _az(repo, up.rewrite(BODY, {"pr": URL}))
    assert values(_update(repo))["UPDATED"] == "no-change"
    assert repo.calls("repos", "pr", "update") == []


@pytest.mark.parametrize(
    "run", [{"result": "failed"}, {"status": "inProgress"}, {"sourceVersion": OLD}]
)
def test_a_run_that_did_not_pass_on_head_blocks_the_write(repo: Checkout, run: Any) -> None:
    _az(repo, BODY, run=run)
    detail = assert_stop(_update(repo, *ARGS, "--run", "buddy-build=8"), "run-not-succeeded", 1)
    # One STOP names every stale run, so one recovery pass is enough.
    assert "pr run 7" in detail and "buddy-build run 8" in detail
    assert repo.calls("repos") == []


@pytest.mark.parametrize(
    "pr",
    [
        {"sourceRefName": "refs/heads/other"},
        {"repository": {"name": "Other"}},
        {"repository": None},
        {"forkSource": {"name": "refs/heads/x"}},
    ],
)
def test_the_pr_of_another_branch_is_not_written(repo: Checkout, pr: Any) -> None:
    _az(repo, BODY, pr=pr)
    assert_stop(_update(repo), "pr-mismatch", 1)
    assert repo.calls("repos", "pr", "update") == []


def test_a_readback_that_differs_stops(repo: Checkout) -> None:
    _az(repo, BODY, "@/tmp/body")
    assert_stop(_update(repo), "readback-mismatch", 3)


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
    assert_stop(_update(repo), reason, 1)
    assert repo.calls("repos", "pr", "update") == []


def test_a_description_with_a_leading_dash_stays_a_value(repo: Checkout) -> None:
    _az(repo, "--status=abandoned", up.rewrite("--status=abandoned", {"pr": URL}))
    assert _update(repo).exit_code == 0
    (call,) = repo.calls("repos", "pr", "update")
    assert any(part.startswith("--description=--status=abandoned") for part in call)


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
    assert_stop(_update(repo, *argv), "invalid-args", 2)
    assert repo.calls() == []


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated(repo: Checkout, fmt: str) -> None:
    _az(repo, up.rewrite(BODY, {"pr": URL}))
    done = repo.script(up.SCRIPT, *ARGS, "--output-format", fmt)
    assert (done.returncode, done.stderr) == (0, "")
    if fmt == "human":
        assert assert_protocol(done.stdout, 0) == "NEXT: report"
    else:
        assert assert_envelope(done.stdout, 0)["Data"]["RUN"] == "pr 7 completed/succeeded"


def test_runs_print_in_pipeline_order(repo: Checkout) -> None:
    _az(repo, BODY, "x")
    result = _update(repo, "--pr-id", "41", "--run", "buddy-release=9", "--run", "pr=7")
    assert [row.split()[0] for row in all_of(result, "RUN")] == ["pr", "buddy-release"]


def test_links_of_an_earlier_session_are_replaced_or_unticked() -> None:
    old = URL.replace("buildId=7", "buildId=1")
    body = f"## Validation\n- [x] PR build: {old}\n- [x] Buddy build: {old}\n- [x] PR build by hand"
    after = up.rewrite(body, {"pr": URL})
    assert after == (
        f"## Validation\n- [x] PR build: {URL}\n- [ ] Buddy build: {old}\n"
        f"- [x] PR build by hand\n\n{BLOCK}"
    )
    assert up.rewrite(after, {"pr": URL}) == after
