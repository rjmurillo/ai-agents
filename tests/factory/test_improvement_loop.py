"""CLI entry: the error contract, gh failure classification, trust, and documentation checks."""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    REPO_ROOT,
    Comment,
    Issue,
    LoopError,
)
from tests.factory.factory_helpers import (
    GhReply,
    check_contains,
    check_equal,
    check_flag,
    comment,
    issue,
    printed,
)

if TYPE_CHECKING:
    from pathlib import Path

SUBCOMMANDS = ("validate", "queue", "ledger", "claim", "check-paths", "scoreboard")
GH_TIMEOUT = 30


# ``main`` matches subprocess errors by module name, so this stand-in needs no subprocess import.
GhTimeoutError: type[Exception] = type("TimeoutExpired", (Exception,), {"__module__": "subprocess"})


def _fail_fetch(monkeypatch: pytest.MonkeyPatch, error: BaseException) -> None:
    def fetch(_owner: str, _repo: str, _label: str, _state: str) -> list[Issue]:
        raise error

    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
    monkeypatch.setattr(github, "fetch_issues", fetch)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (SystemExit(3), EXIT_EXTERNAL),
        (SystemExit(4), EXIT_AUTH),
        (SystemExit(2), EXIT_CONFIG),
        (SystemExit(1), EXIT_EXTERNAL),
        (SystemExit(None), EXIT_EXTERNAL),
        (SystemExit("boom"), EXIT_EXTERNAL),
        (RuntimeError("bad shape"), EXIT_EXTERNAL),
        (GhTimeoutError("gh timed out"), EXIT_EXTERNAL),
        (OSError("no gh"), EXIT_EXTERNAL),
        (FileNotFoundError("gh"), EXIT_CONFIG),
        (LoopError(EXIT_AUTH, "denied"), EXIT_AUTH),
    ],
)
def test_failing_fetch_in_queue_emits_json_and_maps_the_code(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: BaseException,
    expected: int,
) -> None:
    _fail_fetch(monkeypatch, error)
    check_equal(cli.main(["queue"]), expected, "exit code")
    captured = capsys.readouterr()
    check_contains(captured.out, '"error"')
    check_flag(bool(captured.err.strip()), "message on stderr", expected=True)


def test_an_unrelated_exception_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    _fail_fetch(monkeypatch, ValueError("a bug"))
    with pytest.raises(ValueError, match="a bug"):
        cli.main(["queue"])


def test_system_exit_message_names_the_helper_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fail_fetch(monkeypatch, SystemExit(3))
    cli.main(["queue"])
    check_contains(str(printed(capsys)["error"]), "exited with code 3")


def test_logic_error_keeps_its_details(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fail_fetch(monkeypatch, LoopError(EXIT_LOGIC, "nope", ["a", "b"]))
    check_equal(cli.main(["queue"]), EXIT_LOGIC, "exit code")
    check_equal(printed(capsys), {"error": "nope", "errors": ["a", "b"]}, "output")


def test_the_cause_of_a_loop_error_is_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failure = LoopError(EXIT_CONFIG, "cannot read the blueprint")
    failure.__cause__ = OSError("disk gone")
    _fail_fetch(monkeypatch, failure)
    check_equal(cli.main(["queue"]), EXIT_CONFIG, "exit code")
    check_equal(printed(capsys), {"error": "cannot read the blueprint: disk gone"}, "output")


def test_usage_errors_stay_argparse_exit_two() -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["no-such-command"])
    check_equal(excinfo.value.code, EXIT_CONFIG, "exit code")


@pytest.mark.parametrize("name", SUBCOMMANDS)
def test_every_subcommand_is_registered(name: str) -> None:
    argv = [name, "--base", "main"] if name == "check-paths" else [name]
    check_equal(cli.build_parser().parse_args(argv).command, name, "command")


def test_check_paths_defaults_to_the_origin_main_trusted_ref() -> None:
    args = cli.build_parser().parse_args(["check-paths", "--base", "abc"])
    check_equal(args.upstream_ref, "origin/main", "upstream_ref")


def test_check_paths_requires_a_base() -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.build_parser().parse_args(["check-paths"])
    check_equal(excinfo.value.code, EXIT_CONFIG, "exit code")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("HTTP 401: Bad credentials (https://api.github.com/)", EXIT_AUTH),
        ("HTTP 403: Resource not accessible by integration", EXIT_AUTH),
        ("gh: To use GitHub CLI, set the GH_TOKEN environment variable", EXIT_AUTH),
        ("You are not logged in to any GitHub hosts. Run gh auth login", EXIT_AUTH),
        ("gh: API rate limit exceeded for user ID 1 (HTTP 403)", EXIT_EXTERNAL),
        ("You have exceeded a secondary rate limit (HTTP 403)", EXIT_EXTERNAL),
        ("HTTP 502: Bad Gateway", EXIT_EXTERNAL),
        ("GitHub access is not enabled for this session (HTTP 403)", EXIT_EXTERNAL),
        ("dial tcp: lookup api.github.com: no such host", EXIT_EXTERNAL),
        ("", EXIT_EXTERNAL),
    ],
)
def test_failure_exit_code(text: str, expected: int) -> None:
    check_equal(github.failure_exit_code(text), expected, text)


def _reply(monkeypatch: pytest.MonkeyPatch, returncode: int, out: str, err: str) -> None:
    reply = GhReply(returncode, out, err)
    monkeypatch.setattr(github, "_run_gh", lambda _args, **_kwargs: reply)


def test_gh_call_success_parses_json(monkeypatch: pytest.MonkeyPatch) -> None:
    _reply(monkeypatch, 0, '{"a": 1}', "")
    check_equal(github.gh_call(["api", "x"]), {"a": 1}, "parsed")


@pytest.mark.parametrize(
    ("returncode", "out", "err", "expected"),
    [
        (1, "", "HTTP 401: Bad credentials", EXIT_AUTH),
        (1, "", "API rate limit exceeded (HTTP 403)", EXIT_EXTERNAL),
        (0, "not json", "", EXIT_EXTERNAL),
    ],
)
def test_gh_call_failures_map_to_exit_codes(
    monkeypatch: pytest.MonkeyPatch, returncode: int, out: str, err: str, expected: int
) -> None:
    _reply(monkeypatch, returncode, out, err)
    with pytest.raises(LoopError) as excinfo:
        github.gh_call(["api", "x"])
    check_equal(excinfo.value.code, expected, "code")


@pytest.mark.parametrize(
    ("error", "expected"),
    [(FileNotFoundError("gh"), EXIT_CONFIG), (GhTimeoutError("gh timed out"), EXIT_EXTERNAL)],
)
def test_missing_binary_is_config_and_timeout_is_external(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: BaseException,
    expected: int,
) -> None:
    def boom(_args: list[str], **_kwargs: int) -> GhReply:
        raise error

    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
    monkeypatch.setattr(github, "_run_gh", boom)
    check_equal(cli.main(["scoreboard"]), expected, "exit code")
    check_contains(capsys.readouterr().out, '"error"')


def _label_replies(
    monkeypatch: pytest.MonkeyPatch, lookup: GhReply, created: GhReply
) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake(args: list[str], **_kwargs: int) -> GhReply:
        calls.append(args)
        return created if "POST" in args else lookup

    monkeypatch.setattr(github, "_run_gh", fake)
    return calls


def test_ensure_label_creates_a_missing_label(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _label_replies(monkeypatch, GhReply(1, "", "HTTP 404: Not Found"), GhReply(0, "{}", ""))
    github.ensure_label("o", "r", "factory-loop")
    check_equal(len(calls), 2, "calls")
    check_contains(" ".join(calls[1]), "-X POST", "name=factory-loop")


def test_ensure_label_leaves_an_existing_label(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _label_replies(monkeypatch, GhReply(0, "{}", ""), GhReply(0, "{}", ""))
    github.ensure_label("o", "r", "factory-loop")
    check_equal(len(calls), 1, "calls")


def test_ensure_label_reports_a_lookup_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    _label_replies(monkeypatch, GhReply(1, "", "HTTP 401: Bad credentials"), GhReply(0, "{}", ""))
    with pytest.raises(LoopError, match="label lookup failed") as excinfo:
        github.ensure_label("o", "r", "factory-loop")
    check_equal(excinfo.value.code, EXIT_AUTH, "code")


def test_create_issue_returns_the_new_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    _reply(monkeypatch, 0, '{"number": 12}', "")
    check_equal(github.create_issue("o", "r", "t", "b", "l").get("number"), 12, "number")


def test_create_issue_rejects_an_unexpected_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    _reply(monkeypatch, 0, "[]", "")
    with pytest.raises(LoopError, match="unexpected shape") as excinfo:
        github.create_issue("o", "r", "t", "b", "l")
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


@pytest.mark.parametrize("association", ["OWNER", "MEMBER", "COLLABORATOR"])
def test_trusted_associations(association: str) -> None:
    check_flag(github.is_trusted(comment("x", association)), association, expected=True)
    check_flag(
        github.is_trusted(issue(1, "x", author_association=association)), association, expected=True
    )


@pytest.mark.parametrize("association", ["CONTRIBUTOR", "FIRST_TIMER", "NONE", None, "owner"])
def test_untrusted_associations(association: str | None) -> None:
    check_flag(github.is_trusted(comment("x", association)), str(association), expected=False)


def test_missing_field_is_untrusted() -> None:
    empty: Comment = {}
    check_flag(github.is_trusted(empty), "empty comment", expected=False)


LOOP_FILES = [
    *sorted((REPO_ROOT / "scripts/factory").glob("*.py")),
    *sorted((REPO_ROOT / "tests/factory").glob("*.py")),
    *sorted(DEFAULT_BLUEPRINT.parent.rglob("*.md")),
    DEFAULT_BLUEPRINT,
]
BARE_INVOCATION = re.compile(r"(?<!uv run )\bpython3?\s+(?:-\S+\s+)*\S*improvement_loop\.py")
EM_DASH = "\u2014"
EN_DASH = "\u2013"


@pytest.mark.parametrize("path", LOOP_FILES, ids=lambda p: p.name)
def test_invocations_use_uv_run_python(path: Path) -> None:
    if "tests/factory" in str(path):
        return
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if "improvement_loop.py" in line and BARE_INVOCATION.search(line):
            pytest.fail(f"{path.name}:{number}: {line.strip()}")


@pytest.mark.parametrize("path", LOOP_FILES, ids=lambda p: p.name)
def test_no_em_or_en_dashes(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    found = [dash for dash in (EM_DASH, EN_DASH) if dash in text]
    check_equal(found, [], f"{path.name} dashes")
