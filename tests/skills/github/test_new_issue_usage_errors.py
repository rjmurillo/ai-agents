"""new_issue.py names every usage error in one run (issue #7814)."""

import json

import pytest

from .new_issue_harness import (
    AGENT_ARGS,
    BLOCKED_BY,
    BOTH_FLAGS_REQUIRED,
    SIGNAL,
    STEP0_BODY,
    _error,
    _run,
    main,
    resolve_repo_fixture,  # noqa: F401  (autouse fixture)
)

AGENT = ["--title", "T", "--source", "agent"]
HUMAN_FORMAT = ["--output-format", "human"]
TOKEN = "ghp_" + "D" * 36


def _failed_run(argv, capsys, resolve_repo) -> dict:
    """Run a refused request and return its one error envelope's Error object."""
    rc, gh = _run(argv)
    assert rc == 2
    assert gh.calls == []
    resolve_repo.assert_not_called()
    # json.loads fails on a second envelope, so this also counts them.
    return json.loads(capsys.readouterr().out)["Error"]


@pytest.fixture(name="shared_body")
def shared_body_fixture(tmp_path):
    """A group-writable body file in a directory other users can enter."""
    folder = tmp_path / "shared"
    folder.mkdir()
    folder.chmod(0o755)
    path = folder / "body.md"
    path.write_text("Context.\n", encoding="utf-8")
    path.chmod(0o664)
    tmp_path.chmod(0o755)
    return path


def test_agent_without_step0_flags_names_both(capsys, resolve_repo):
    error = _failed_run([*AGENT, "--body", "Context."], capsys, resolve_repo)
    assert error == {"Message": BOTH_FLAGS_REQUIRED, "Code": 2, "Type": "InvalidParams"}


def test_unreadable_body_file_and_both_flags_are_named_together(capsys, resolve_repo, shared_body):
    """The measured case of issue #7814: one run instead of three."""
    error = _failed_run([*AGENT, "--body-file", str(shared_body)], capsys, resolve_repo)
    message = error["Message"]
    assert message.startswith("3 usage errors: [1] Failed to read body file")
    assert "group-writable" in message
    # The unread file may carry a Step 0 block, so the flags are not simply required.
    condition = "is required when --source=agent and the body carries no Step 0 block"
    assert f"[2] --blocked-by {condition}" in message
    assert f"[3] --signal {condition}" in message


def test_unreadable_body_file_alone_keeps_its_own_message(capsys, resolve_repo, shared_body):
    argv = ["--title", "T", *AGENT_ARGS, "--body-file", str(shared_body)]
    message = _failed_run(argv, capsys, resolve_repo)["Message"]
    assert message.startswith("Failed to read body file")


def test_missing_body_file_with_another_error_is_invalid_params(capsys, resolve_repo, tmp_path):
    argv = ["--title", " ", *AGENT_ARGS, "--body-file", str(tmp_path / "no.md")]
    error = _failed_run(argv, capsys, resolve_repo)
    assert error["Type"] == "InvalidParams"
    assert error["Message"].startswith("2 usage errors: [1] Title cannot be empty. [2] Body file")


def test_errors_in_every_input_are_named_in_order(capsys, resolve_repo):
    body = "Context.\n\n<!-- source:human -->"
    argv = ["--title", "", "--source", "agent", "--milestone", " ", "--labels", "source:human"]
    message = _failed_run([*argv, "--body", body], capsys, resolve_repo)["Message"]
    parts = [
        "6 usage errors: ",
        "[1] Title cannot be empty.",
        "[2] Milestone cannot be empty.",
        "[3] body carries <!-- source:human -->",
        "[4] --labels carries source:human",
        "[5] --blocked-by is required",
        "[6] --signal is required",
    ]
    positions = [message.index(part) for part in parts]
    assert positions == sorted(positions)
    assert "\n" not in message


def test_escaped_newline_body_reports_flags_with_the_step0_condition(capsys, resolve_repo):
    """A body without line breaks hides its headings, so its Step 0 block is unknown."""
    body = STEP0_BODY.replace("\n", "\\n")
    message = _failed_run([*AGENT, "--body", body], capsys, resolve_repo)["Message"]
    assert "literal backslash-n" in message
    assert "[2] --blocked-by is required when --source=agent and the body carries no" in message


def test_human_source_with_unreadable_body_needs_no_flags(capsys, resolve_repo, shared_body):
    argv = ["--title", "T", "--source", "human", "--body-file", str(shared_body)]
    message = _failed_run(argv, capsys, resolve_repo)["Message"]
    assert message.startswith("Failed to read body file")
    assert "--blocked-by" not in message


def test_body_step0_names_both_empty_answers_and_the_extra_flags(capsys, resolve_repo):
    body = "## Step 0\n\n### Q3\n\n### Q5\n"
    argv = ["--title", "T", *AGENT_ARGS, "--body", body]
    assert _failed_run(argv, capsys, resolve_repo)["Message"] == (
        "3 usage errors: "
        "[1] Body already carries a Step 0 block; drop --blocked-by and --signal. "
        "[2] Step 0 ### Q3 is required when --source=agent "
        "[3] Step 0 ### Q5 is required when --source=agent"
    )


def test_one_answer_names_its_heading_and_every_hedge(capsys, resolve_repo):
    signal = "## Trend\nusers want this down the road"
    argv = [*AGENT, "--blocked-by", BLOCKED_BY, "--signal", signal]
    assert _failed_run(argv, capsys, resolve_repo)["Message"] == (
        "3 usage errors: "
        "[1] --signal must not contain a Markdown heading line "
        "[2] --signal contains hedge phrase 'users want' "
        "[3] --signal contains hedge phrase 'down the road'"
    )


@pytest.mark.parametrize(
    ("answer", "named", "count"),
    [
        (f"run 1 leaked {TOKEN}", ["Step 0 ### Q5"], 1),
        (f"run 1 failed <!-- {TOKEN} -->", ["Step 0 block"], 1),
        (f"run 1 leaked {TOKEN} <!-- {TOKEN[:-1]}E -->", ["Step 0 ### Q5", "Step 0 block"], 2),
    ],
    ids=["visible", "hidden", "visible-and-hidden"],
)
def test_each_step0_secret_is_named_once_and_never_shown(capsys, answer, named, count):
    body = STEP0_BODY.replace("run 123 failed 4 times today", answer)
    rc, gh = _run([*AGENT, "--body", body])
    assert rc == 2
    assert gh.calls == []
    message = _error(capsys)
    assert message.count("carries a secret-shaped value") == count
    assert all(f"{field} carries" in message for field in named)
    assert "ghp_" not in message


def test_human_format_prints_one_line(capsys):
    """``_run`` forces JSON, so this test calls main itself."""
    assert main([*AGENT, "--signal", SIGNAL, "--labels", "source:human", *HUMAN_FORMAT]) == 2
    assert capsys.readouterr().out == (
        "\033[31m[FAIL] 2 usage errors: "
        "[1] --labels carries source:human, which conflicts with --source agent "
        "[2] --blocked-by is required when --source=agent\033[0m\n"
    )
