"""new_issue.py names every usage error in one run (issue #7814)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal

from . import new_issue_harness
from .new_issue_harness import (
    AGENT_ARGS,
    BLOCKED_BY,
    BOTH_FLAGS_REQUIRED,
    SIGNAL,
    STEP0_BODY,
    _run,
    main,
)

if TYPE_CHECKING:
    from pathlib import Path
    from unittest.mock import MagicMock

# pytest finds a fixture by module attribute; this one is autouse.
resolve_repo_fixture = new_issue_harness.resolve_repo_fixture

AGENT = ["--title", "T", "--source", "agent"]
HUMAN_FORMAT = ["--output-format", "human"]
TOKEN = "ghp_" + "D" * 36
OTHER_TOKEN = "ghp_" + "E" * 36
AWS_KEY = "AKIA" + "Q" * 16
USAGE_ERROR = 2
NO_BLOCK = "If the body carries no Step 0 block, "


class Refused:
    """Run a request that must be refused, and keep its one error."""

    def __init__(self, capsys: pytest.CaptureFixture[str], resolve_repo: MagicMock) -> None:
        self.capsys = capsys
        self.resolve_repo = resolve_repo

    def __call__(self, *argv: str) -> str:
        code, gh = _run(list(argv))
        expect_equal(code, USAGE_ERROR)
        expect_equal(gh.calls, [])
        self.resolve_repo.assert_not_called()
        # json.loads fails on a second envelope, so this also counts them.
        self.error = json.loads(self.capsys.readouterr().out)["Error"]
        expect_equal(self.error["Code"], USAGE_ERROR)
        return str(self.error["Message"])


@pytest.fixture(name="refused")
def refused_fixture(capsys: pytest.CaptureFixture[str], resolve_repo: MagicMock) -> Refused:
    return Refused(capsys, resolve_repo)


@pytest.fixture(name="shared_body")
def shared_body_fixture(tmp_path: Path) -> str:
    """Write a group-writable body file in a directory other users can enter.

    Returns:
        The path of the file.
    """
    tmp_path.chmod(0o755)
    path = tmp_path / "body.md"
    path.write_text("Context.\n", encoding="utf-8")
    path.chmod(0o664)
    return str(path)


def test_agent_without_step0_flags_names_both(refused: Refused) -> None:
    expect_equal(refused(*AGENT, "--body", "Context."), BOTH_FLAGS_REQUIRED)
    expect_equal(refused.error["Type"], "InvalidParams")


def test_unreadable_body_file_and_both_flags_are_named_together(
    refused: Refused, shared_body: str
) -> None:
    """The measured case of issue #7814: one run instead of three.

    The unread file may carry a Step 0 block, so each flag error opens with that condition.
    """
    message = refused(*AGENT, "--body-file", shared_body)
    expect(message.startswith("3 usage errors: [1] Failed to read body file"), message)
    expect("group-writable" in message, message)
    expect(f"[2] {NO_BLOCK}--blocked-by is required when --source=agent" in message, message)
    expect(f"[3] {NO_BLOCK}--signal is required when --source=agent" in message, message)


def test_unreadable_body_file_alone_keeps_its_own_message(
    refused: Refused, shared_body: str
) -> None:
    message = refused("--title", "T", *AGENT_ARGS, "--body-file", shared_body)
    expect(message.startswith("Failed to read body file"), message)


def test_human_source_with_unreadable_body_needs_no_flags(
    refused: Refused, shared_body: str
) -> None:
    message = refused("--title", "T", "--source", "human", "--body-file", shared_body)
    expect(message.startswith("Failed to read body file"), message)
    expect("--blocked-by" not in message, message)


def test_missing_body_file_with_another_error_is_invalid_params(
    refused: Refused, tmp_path: Path
) -> None:
    message = refused("--title", " ", *AGENT_ARGS, "--body-file", str(tmp_path / "no.md"))
    expect(message.startswith("2 usage errors: [1] Title cannot be empty. [2] Body file"), message)
    expect_equal(refused.error["Type"], "InvalidParams")


def test_missing_body_file_first_does_not_set_the_shared_type(
    refused: Refused, tmp_path: Path
) -> None:
    message = refused(*AGENT, "--body-file", str(tmp_path / "no.md"))
    expect(message.startswith("3 usage errors: [1] Body file not found"), message)
    expect_equal(refused.error["Type"], "InvalidParams")


def test_a_hedge_is_named_without_a_condition_when_the_body_is_unread(
    refused: Refused, shared_body: str
) -> None:
    flags = ["--blocked-by", BLOCKED_BY, "--signal", "we believe it breaks"]
    message = refused(*AGENT, *flags, "--body-file", shared_body)
    expect(message.endswith(" [2] --signal contains hedge phrase 'we believe'"), message)


def test_errors_in_every_input_are_named_in_order(refused: Refused) -> None:
    argv = ["--title", "", "--source", "agent", "--milestone", " ", "--labels", "source:human"]
    names = ["--owner", "bad owner", "--repo", "bad/repo"]
    message = refused(*argv, *names, "--body", "Context.\n\n<!-- source:human -->")
    parts = [
        "8 usage errors: [1] Title cannot be empty.",
        "[2] Milestone cannot be empty.",
        "[3] Invalid GitHub owner name: bad owner",
        "[4] Invalid GitHub repository name: bad/repo",
        "[5] body carries <!-- source:human -->",
        "[6] --labels carries source:human",
        "[7] --blocked-by is required",
        "[8] --signal is required",
    ]
    positions = [message.find(part) for part in parts]
    expect(-1 not in positions, message)
    expect_equal(positions, sorted(positions))
    expect("\n" not in message, "the message has more than one line")


def test_an_invalid_owner_alone_keeps_its_own_message(refused: Refused) -> None:
    message = refused("--title", "T", *AGENT_ARGS, "--owner", "bad owner", "--repo", "r")
    expect_equal(message, "Invalid GitHub owner name: bad owner")


def test_escaped_newline_body_reports_flags_with_the_step0_condition(refused: Refused) -> None:
    """A body without line breaks hides its headings, so its Step 0 block is unknown."""
    message = refused(*AGENT, "--body", STEP0_BODY.replace("\n", "\\n"))
    expect("literal backslash-n" in message, message)
    expect(f"[2] {NO_BLOCK}--blocked-by is required when --source=agent" in message, message)


def test_body_step0_names_both_empty_answers_and_the_extra_flags(refused: Refused) -> None:
    body = "## Step 0\n\n### Q3\n\n### Q5\n"
    expect_equal(
        refused("--title", "T", *AGENT_ARGS, "--body", body),
        "3 usage errors: "
        "[1] Body already carries a Step 0 block; drop --blocked-by and --signal. "
        "[2] Step 0 ### Q3 is required when --source=agent "
        "[3] Step 0 ### Q5 is required when --source=agent",
    )


def test_one_answer_names_its_heading_and_every_hedge(refused: Refused) -> None:
    signal = "## Trend\nusers want this down the road"
    expect_equal(
        refused(*AGENT, "--blocked-by", BLOCKED_BY, "--signal", signal),
        "3 usage errors: "
        "[1] --signal must not contain a Markdown heading line "
        "[2] --signal contains hedge phrase 'users want' "
        "[3] --signal contains hedge phrase 'down the road'",
    )


@pytest.mark.parametrize(
    ("answer", "named"),
    [
        (f"run 1 leaked {TOKEN}", ["Step 0 ### Q5"]),
        (f"run 1 leaked {TOKEN} and {OTHER_TOKEN}", ["Step 0 ### Q5"]),
        (f"run 1 leaked {TOKEN} and {AWS_KEY}", ["Step 0 ### Q5", "Step 0 ### Q5"]),
        (f"run 1 failed <!-- {TOKEN} -->", ["Step 0 block"]),
        (f"run 1 leaked {TOKEN} <!-- {OTHER_TOKEN} -->", ["Step 0 ### Q5"]),
        (f"run 1 Authorization: <!-- x -->Bearer {TOKEN}", ["Step 0 ### Q5"]),
        (f"run 1\n\n## Notes\n\n```\n## Step 0\n{TOKEN}\n```", ["Step 0 block"]),
    ],
    ids=[
        "visible",
        "two-alike",
        "two-kinds",
        "hidden",
        "visible-and-hidden",
        "split-by-comment",
        "second-region",
    ],
)
def test_each_step0_secret_is_named_and_never_shown(
    refused: Refused, answer: str, named: list[str]
) -> None:
    message = refused(*AGENT, "--body", STEP0_BODY.replace("run 123 failed 4 times today", answer))
    expect_equal(message.count("carries a secret-shaped value"), len(named))
    for field in named:
        expect(f"{field} carries" in message, message)
    expect_equal(", 2 times)" in message, OTHER_TOKEN in answer and "<!--" not in answer)
    expect(not any(secret in message for secret in (TOKEN, OTHER_TOKEN, AWS_KEY)), "secret shown")


def test_human_format_prints_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    """``_run`` forces JSON, so this test calls main itself."""
    code = main([*AGENT, "--signal", SIGNAL, "--labels", "source:human", *HUMAN_FORMAT])
    expect_equal(code, USAGE_ERROR)
    expect_equal(
        capsys.readouterr().out,
        "\033[31m[FAIL] 2 usage errors: "
        "[1] --labels carries source:human, which conflicts with --source agent "
        "[2] --blocked-by is required when --source=agent\033[0m\n",
    )
