"""Shared helpers for the pipeline-validator driver-script tests.

Git is real. ``origin`` carries an Azure DevOps SSH URL, and ``core.sshCommand``
points at a stub that serves a local bare repository, so a push is a true push
and no test reaches the network. ``az`` is a fake binary on ``PATH``
(ADR-127 decision 8).
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL = REPO_ROOT / "src" / "claude" / "skills" / "pipeline-validator"
SCRIPTS = SKILL / "scripts"
SCHEMA = REPO_ROOT / ".agents" / "schemas" / "skill-output.schema.json"
for entry in (str(SCRIPTS), str(Path(__file__).resolve().parents[1])):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import _fake_cli as fc
import _pv_ado as ado
from _pv_protocol import Result

ORG = "https://dev.azure.com/contoso"
PROJECT = "Fabrikam Fiber"
REPO = "Contoso.Telemetry"
BRANCH = "feature/add-telemetry"
ORIGIN = f"git@ssh.dev.azure.com:v3/contoso/Fabrikam%20Fiber/{REPO}"
TARGET_ARGS = ("--org", ORG, "--project", PROJECT)
OLD = "b" * 40


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return done.stdout.strip()


@dataclass
class Checkout:
    """A git checkout with an Azure DevOps origin, plus a fake ``az``."""

    root: Path
    bare: Path
    bin_dir: Path
    log: Path
    path: str
    sleeps: list[float] = field(default_factory=list)

    @property
    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD")

    @property
    def remote_head(self) -> str:
        return git(self.bare, "rev-parse", BRANCH)

    def az(self, *rules: dict[str, Any]) -> None:
        fc.install(self.bin_dir, "az", list(rules), self.log)

    def calls(self, *tokens: str) -> list[list[str]]:
        """Return the az calls whose first arguments are ``tokens``."""
        return [call for call in fc.calls(self.log) if tuple(call[: len(tokens)]) == tokens]

    def commit(self, name: str, text: str, message: str = "work") -> str:
        (self.root / name).write_text(text, encoding="utf-8")
        git(self.root, "add", name)
        git(self.root, "commit", "-q", "-m", message)
        return self.head

    def call(self, module: ModuleType, act: str, *argv: str) -> Result:
        """Run one script in this process and return its result."""
        build: Callable[[], Any] = getattr(
            module, "build_parser", lambda: ado.Parser(module.SCRIPT)
        )
        return ado.build_result(
            [*TARGET_ARGS, *argv], build(), module.REASONS, getattr(module, act), self.root
        )

    def script(self, name: str, *argv: str) -> subprocess.CompletedProcess[str]:
        """Run one script the way the locator does: a fresh ``python3 -I``."""
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / name), *TARGET_ARGS, *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=self.root,
            env={"PATH": self.path, "HOME": str(self.root.parent)},
            timeout=60,
            check=False,
        )


def symlink_or_skip(link: Path, target: str | Path) -> None:
    """Create ``link``, or skip where the platform grants no symlink privilege."""
    try:
        link.symlink_to(target)
    except OSError as exc:
        if sys.platform != "win32":
            raise
        pytest.skip(f"cannot create symbolic links here: {exc}")


def values(result: Result) -> dict[str, str]:
    return dict(result.lines)


def all_of(result: Result, key: str) -> list[str]:
    return [value for name, value in result.lines if name == key]


def assert_stop(result: Result, reason: str, code: int) -> str:
    """Assert the terminal line is ``STOP: <reason>`` with ``code``. Return its detail."""
    assert result.terminal is not None
    kind, text = result.terminal
    assert (kind, text.split(" ")[0], result.exit_code) == ("STOP", reason, code), text
    return text


def assert_protocol(text: str, code: int) -> str:
    """Assert the ADR-127 decision 4 shape. Return the terminal line."""
    lines = text.rstrip("\n").split("\n")
    last = lines[-1]
    assert [line for line in lines if line.startswith(("NEXT:", "STOP:"))] == [last]
    assert (code == 0) if last.startswith("NEXT: ") else (code in {1, 2, 3, 4})
    for line in lines[:-1]:
        key, sep, _value = line.partition(": ")
        assert sep and key == key.upper(), line
    assert len(lines) <= 60
    assert len(text.encode("utf-8")) <= 32000
    assert "\x1b[" not in text
    return last


def assert_envelope(text: str, code: int) -> dict[str, Any]:
    """Assert the ADR-103 envelope for ``code``. Return it."""
    import jsonschema

    envelope: dict[str, Any] = json.loads(text)
    jsonschema.validate(envelope, json.loads(SCHEMA.read_text(encoding="utf-8")))
    assert envelope["Success"] is (code == 0)
    assert len(text.encode("utf-8")) <= 32000
    if code:
        assert envelope["Error"]["Code"] == code
        assert envelope["Data"]["STOP"] == envelope["Error"]["Message"]
    else:
        assert envelope["Error"] is None and envelope["Data"]["NEXT"]
    return envelope
