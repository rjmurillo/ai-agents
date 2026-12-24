"""Every command under the github skill's ``scripts/pr/`` accepts ``--output-format``.

Issue #7855: 18 commands rejected the flag, so a caller that passed it for
consistency got a usage error before the command did any work.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

_PR_SCRIPTS = Path(__file__).resolve().parents[1] / "src/claude/skills/github/scripts/pr"

# Modules that other scripts import. They have no command line of their own.
_HELPER_MODULES = frozenset(
    {
        "auto_merge_guard.py",
        "close_pr_steps.py",
        "closing_claim_extraction.py",
        "code_scanning_errors.py",
        "code_scanning_sarif.py",
        "code_scanning_scope.py",
        "code_scanning_transport.py",
        "commit_ancestry.py",
        "pr_comment_dedupe.py",
        "pr_comment_lookup.py",
        "pr_context_helpers.py",
        "pr_validations.py",
    }
)
_COMMANDS = sorted(p.name for p in _PR_SCRIPTS.glob("*.py") if p.name not in _HELPER_MODULES)
_CHOICES = re.compile(r"--output-format \{json,human,auto\}")


def _run(script: str, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_PR_SCRIPTS / script), *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize("script", _COMMANDS)
def test_help_lists_the_flag_with_the_standard_choices(script: str) -> None:
    result = _run(script, "--help")

    assert result.returncode == 0, result.stderr
    assert _CHOICES.search(" ".join(result.stdout.split())), (
        f"{script} --help does not list --output-format {{json,human,auto}}. Add the flag, or "
        "add the file to _HELPER_MODULES when it is not a command."
    )


@pytest.mark.parametrize("script", _COMMANDS)
def test_an_unknown_format_is_a_usage_error_on_the_flag_itself(script: str) -> None:
    result = _run(script, "--output-format", "yaml")

    assert result.returncode == 2
    assert "argument --output-format: invalid choice" in result.stderr


@pytest.mark.parametrize("script", sorted(_HELPER_MODULES))
def test_an_exempt_module_exists_and_has_no_command_line(script: str) -> None:
    source = (_PR_SCRIPTS / script).read_text(encoding="utf-8")

    assert "ArgumentParser(" not in source
    assert '__name__ == "__main__"' not in source


def test_the_scan_found_the_commands() -> None:
    assert "test_pr_merge_ready.py" in _COMMANDS
    assert len(_COMMANDS) > 40
