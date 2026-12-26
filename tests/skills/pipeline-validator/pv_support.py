#!/usr/bin/env python3
"""Shared helpers for the pipeline-validator driver-script tests.

Git is real. ``origin`` carries an Azure DevOps SSH URL, and ``core.sshCommand``
points at a stub that serves a local bare repository, so a push is a true push
and no test reaches the network. ``az`` is a fake binary on ``PATH``
(ADR-127 decision 8). ``conftest.py`` puts the script folder on ``sys.path``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import fake_cli as fc
import jsonschema
import pv_ado as ado
import pytest
from pv_exec import Outcome, run

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from types import ModuleType

    from fake_cli import Json, JsonValue
    from pv_protocol import Result

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL = REPO_ROOT / "src" / "claude" / "skills" / "pipeline-validator"
SCRIPTS = SKILL / "scripts"
SCHEMA = REPO_ROOT / ".agents" / "schemas" / "skill-output.schema.json"
MAX_LINES = 60
MAX_BYTES = 32000

ORG = "https://dev.azure.com/contoso"
PROJECT = "Fabrikam Fiber"
REPO = "Contoso.Telemetry"
BRANCH = "feature/add-telemetry"
ORIGIN = f"git@ssh.dev.azure.com:v3/contoso/Fabrikam%20Fiber/{REPO}"
TARGET_ARGS = ("--org", ORG, "--project", PROJECT)
OLD = "b" * 40


def git(cwd: Path, *args: str) -> str:
    done = run(["git", *args], cwd)
    expect_equal(done.code, 0)
    return str(done.stdout).strip()


class Checkout(NamedTuple):
    """A git checkout with an Azure DevOps origin, plus a fake ``az``."""

    root: Path
    bare: Path
    bin_dir: Path
    log: Path
    sleeps: list[float]

    @property
    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD")

    @property
    def remote_head(self) -> str:
        return git(self.bare, "rev-parse", BRANCH)

    def az(self, *rules: Json) -> None:
        fc.install(self.bin_dir, "az", list(rules), self.log)

    def calls(self, *tokens: str) -> list[list[str]]:
        """Read the az calls whose first arguments are ``tokens``.

        Returns:
            One argument list for each call.
        """
        return [call for call in fc.calls(self.log) if tuple(call[: len(tokens)]) == tokens]

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def commit(self, name: str, text: str, message: str = "work") -> str:
        self.write(name, text)
        git(self.root, "add", name)
        git(self.root, "commit", "-q", "-m", message)
        return self.head

    def call(self, module: ModuleType, act: str, *argv: str) -> Result:
        """Run one script in this process.

        Returns:
            Its result.
        """
        parser = parser_of(module)
        full = [*TARGET_ARGS, *argv]
        return ado.build_result(full, parser, module.REASONS, getattr(module, act), self.root)

    def script(self, name: str, *argv: str) -> Outcome:
        """Run one script the way the locator does: a fresh ``python3 -I``.

        Returns:
            Its exit code and output.
        """
        command = [sys.executable, "-I", str(SCRIPTS / name), *TARGET_ARGS, *argv]
        return run(command, self.root, 60)


def parser_of(module: ModuleType) -> ado.Parser:
    if hasattr(module, "build_parser"):
        return module.build_parser()
    return ado.Parser(module.SCRIPT)


def symlink_or_skip(link: Path, target: str | Path) -> None:
    """Create ``link``, or skip where the platform grants no symlink privilege."""
    try:
        link.symlink_to(target)
    except OSError as exc:
        pytest.skip(f"cannot create symbolic links here: {exc}")


def expect_in(part: str, text: str | list[str]) -> None:
    expect(part in text, f"{part!r} is not in {text!r}")


def expect_start(text: str, start: str) -> None:
    expect(text.startswith(start), f"{text!r} does not start with {start!r}")


def values(result: Result) -> dict[str, str]:
    return dict(result.lines)


def all_of(result: Result, key: str) -> list[str]:
    return [value for name, value in result.lines if name == key]


def check_stop(result: Result, reason: str, code: int) -> str:
    """Check that the terminal line is ``STOP: <reason>`` with ``code``.

    Returns:
        The text behind ``STOP: ``.
    """
    kind, text = result.terminal or ("", "")
    expect(
        (kind, text.partition(" ")[0], result.exit_code) == ("STOP", reason, code),
        f"wanted STOP {reason} with exit {code}, got {kind} {text} with {result.exit_code}",
    )
    return str(text)


def check_next(result: Result, act: str) -> None:
    expect_equal(result.terminal, ("NEXT", act))


def check_protocol(text: str, code: int) -> str:
    """Check the ADR-127 decision 4 shape.

    Returns:
        The terminal line.
    """
    lines = text.rstrip("\n").split("\n")
    last = lines[-1]
    expect_equal([line for line in lines if line.startswith(("NEXT:", "STOP:"))], [last])
    expect_equal(last.startswith("NEXT: "), code == 0)
    for line in lines[:-1]:
        key, sep, _value = line.partition(": ")
        expect(sep and key == key.upper(), f"no KEY: value line: {line}")
    expect(len(lines) <= MAX_LINES, "too many lines")
    expect(len(text.encode("utf-8")) <= MAX_BYTES, "too many bytes")
    expect("\x1b[" not in text, "a terminal escape reached the output")
    return last


def check_envelope(text: str, code: int) -> dict[str, str]:
    """Check the ADR-103 envelope for ``code``.

    Returns:
        Its ``Data`` object.
    """
    envelope: Json = json.loads(text)
    jsonschema.validate(envelope, json.loads(SCHEMA.read_text(encoding="utf-8")))
    expect_equal(envelope["Success"], code == 0)
    expect(len(text.encode("utf-8")) <= MAX_BYTES, "too many bytes")
    data: dict[str, str] = json.loads(text)["Data"]
    error: JsonValue = envelope["Error"]
    if code:
        wanted: Json = {"Code": code, "Message": data["STOP"]}
        expect(isinstance(error, dict) and wanted.items() <= error.items(), f"odd error: {error}")
    else:
        expect_equal(error, None)
        expect(data["NEXT"], "the envelope has no NEXT")
    return data
