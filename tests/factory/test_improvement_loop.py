"""CLI entry: the error contract, gh failure classification, and documentation checks."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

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
    LoopError,
)


def _fail_fetch(monkeypatch: pytest.MonkeyPatch, error: BaseException) -> None:
    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))

    def fetch(owner: str, repo: str, label: str, state: str) -> list[dict[str, Any]]:
        raise error

    monkeypatch.setattr(github, "fetch_issues", fetch)


class TestErrorContract:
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
            (subprocess.TimeoutExpired("gh", 30), EXIT_EXTERNAL),
            (OSError("no gh"), EXIT_EXTERNAL),
            (FileNotFoundError("gh"), EXIT_EXTERNAL),
            (LoopError(EXIT_AUTH, "denied"), EXIT_AUTH),
        ],
    )
    def test_failing_fetch_in_queue_emits_json_and_maps_the_code(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        error: BaseException,
        expected: int,
    ) -> None:
        _fail_fetch(monkeypatch, error)
        assert cli.main(["queue"]) == expected
        captured = capsys.readouterr()
        assert "error" in json.loads(captured.out)
        assert captured.err.strip()

    def test_system_exit_message_names_the_helper_code(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _fail_fetch(monkeypatch, SystemExit(3))
        cli.main(["queue"])
        assert "exited with code 3" in json.loads(capsys.readouterr().out)["error"]

    def test_logic_error_keeps_its_details(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _fail_fetch(monkeypatch, LoopError(EXIT_LOGIC, "nope", ["a", "b"]))
        assert cli.main(["queue"]) == EXIT_LOGIC
        assert json.loads(capsys.readouterr().out) == {"error": "nope", "errors": ["a", "b"]}

    def test_usage_errors_stay_argparse_exit_two(self) -> None:
        with pytest.raises(SystemExit) as excinfo:
            cli.main(["no-such-command"])
        assert excinfo.value.code == 2

    def test_every_subcommand_is_registered(self) -> None:
        parser = cli.build_parser()
        for name in ("validate", "queue", "ledger", "claim", "check-paths", "scoreboard"):
            argv = [name, "--base", "main"] if name == "check-paths" else [name]
            assert parser.parse_args(argv).command == name


class TestFailureClassification:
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
    def test_failure_exit_code(self, text: str, expected: int) -> None:
        assert github.failure_exit_code(text) == expected


class TestGhCall:
    def _run(self, monkeypatch: pytest.MonkeyPatch, returncode: int, out: str, err: str) -> None:
        monkeypatch.setattr(
            github,
            "_run_gh",
            lambda args, timeout=10: subprocess.CompletedProcess(args, returncode, out, err),
        )

    def test_success_parses_json(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 0, '{"a": 1}', "")
        assert github.gh_call(["api", "x"]) == {"a": 1}

    def test_auth_failure_maps_to_four(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 1, "", "HTTP 401: Bad credentials")
        with pytest.raises(LoopError) as excinfo:
            github.gh_call(["api", "x"])
        assert excinfo.value.code == EXIT_AUTH

    def test_rate_limited_403_maps_to_three(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 1, "", "API rate limit exceeded (HTTP 403)")
        with pytest.raises(LoopError) as excinfo:
            github.gh_call(["api", "x"])
        assert excinfo.value.code == EXIT_EXTERNAL

    def test_invalid_json_maps_to_three(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 0, "not json", "")
        with pytest.raises(LoopError) as excinfo:
            github.gh_call(["api", "x"])
        assert excinfo.value.code == EXIT_EXTERNAL

    @pytest.mark.parametrize("error", [FileNotFoundError("gh"), subprocess.TimeoutExpired("gh", 1)])
    def test_missing_binary_and_timeout_map_to_three(
        self, monkeypatch: pytest.MonkeyPatch, error: BaseException
    ) -> None:
        def boom(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
            raise error

        monkeypatch.setattr(github, "_run_gh", boom)
        with pytest.raises(LoopError) as excinfo:
            github.gh_call(["api", "x"])
        assert excinfo.value.code == EXIT_EXTERNAL


class TestTrust:
    @pytest.mark.parametrize(
        ("association", "expected"),
        [
            ("OWNER", True),
            ("MEMBER", True),
            ("COLLABORATOR", True),
            ("CONTRIBUTOR", False),
            ("FIRST_TIMER", False),
            ("NONE", False),
            (None, False),
            ("owner", False),
        ],
    )
    def test_is_trusted(self, association: str | None, expected: bool) -> None:
        assert github.is_trusted({"author_association": association}) is expected

    def test_missing_field_is_untrusted(self) -> None:
        assert github.is_trusted({}) is False


LOOP_FILES = [
    *sorted((REPO_ROOT / "scripts/factory").glob("*.py")),
    *sorted((REPO_ROOT / "tests/factory").glob("*.py")),
    *sorted(DEFAULT_BLUEPRINT.parent.rglob("*.md")),
    DEFAULT_BLUEPRINT,
]
BARE_INVOCATION = re.compile(r"(?<!uv run )\bpython3?\s+(?:-\S+\s+)*\S*improvement_loop\.py")


class TestDocumentation:
    @pytest.mark.parametrize("path", LOOP_FILES, ids=lambda p: p.name)
    def test_invocations_use_uv_run_python(self, path: Path) -> None:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if "improvement_loop.py" in line and "tests/factory" not in str(path):
                assert not BARE_INVOCATION.search(line), f"{path.name}:{number}: {line.strip()}"

    @pytest.mark.parametrize("path", LOOP_FILES, ids=lambda p: p.name)
    def test_no_em_or_en_dashes(self, path: Path) -> None:
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text
        assert "\u2013" not in text
