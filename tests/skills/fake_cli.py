"""Fake command-line binaries for driver-script tests (ADR-127 decision 8).

``install(bin_dir, name, rules, log)`` writes an executable called ``name`` into
``bin_dir``. Put ``bin_dir`` first on ``PATH`` and the script under test runs the
fake instead of the real ``git`` or ``az``. No network call can happen.

Each rule has ``argv_contains``, a list of tokens that must appear in the
call's argv in order, and ``responses``, a list of ``{code, stdout, stderr}``.
The first matching rule answers. Its responses are used in order and the last
one repeats. An unmatched call exits 99 with ``fake: no rule`` on stderr, so a
test sees an unexpected command instead of a silent success.

Every call is appended to ``log`` as one JSON array of its argv.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from typing import TYPE_CHECKING, TypeAlias

if TYPE_CHECKING:
    from pathlib import Path

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"
Json: TypeAlias = "dict[str, JsonValue]"

_FAKE_BODY = """
import json, sys
RULES = {rules_path!r}
STATE = {state_path!r}
LOG = {log_path!r}
argv = sys.argv[1:]
with open(LOG, "a", encoding="utf-8") as handle:
    handle.write(json.dumps(argv) + "\\n")
with open(RULES, encoding="utf-8") as handle:
    rules = json.load(handle)
try:
    with open(STATE, encoding="utf-8") as handle:
        state = json.load(handle)
except FileNotFoundError:
    state = {{}}

def matches(tokens):
    position = 0
    for token in tokens:
        try:
            position = argv.index(token, position) + 1
        except ValueError:
            return False
    return True

for index, rule in enumerate(rules):
    if matches(rule["argv_contains"]):
        used = state.get(str(index), 0)
        responses = rule["responses"]
        response = responses[min(used, len(responses) - 1)]
        state[str(index)] = used + 1
        with open(STATE, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        sys.stdout.write(response.get("stdout", ""))
        sys.stderr.write(response.get("stderr", ""))
        sys.exit(response.get("code", 0))
sys.stderr.write("fake: no rule for " + " ".join(argv) + "\\n")
sys.exit(99)
"""


def install(bin_dir: Path, name: str, rules: list[Json], log: Path) -> Path:
    """Write a fake ``name`` binary into ``bin_dir`` that answers from ``rules``.

    Returns:
        The path of the binary.
    """
    bin_dir.mkdir(parents=True, exist_ok=True)
    rules_path = bin_dir / f"{name}.rules.json"
    rules_path.write_text(json.dumps(rules), encoding="utf-8")
    body = _FAKE_BODY.format(
        rules_path=str(rules_path),
        state_path=str(bin_dir / f"{name}.state.json"),
        log_path=str(log),
    )
    target = bin_dir / name
    target.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def calls(log: Path) -> list[list[str]]:
    """Read the call log.

    Returns:
        Every logged argv, oldest first.
    """
    if not log.exists():
        return []
    lines = log.read_text(encoding="utf-8").splitlines()
    return [list(json.loads(line)) for line in lines if line]


def ok(stdout: JsonValue = "", code: int = 0, stderr: str = "") -> Json:
    """Build one response. A non-string ``stdout`` is JSON-encoded.

    Returns:
        The response.
    """
    text = stdout if isinstance(stdout, str) else json.dumps(stdout)
    return {"code": code, "stdout": text, "stderr": stderr}


def rule(*tokens: str, responses: list[JsonValue]) -> Json:
    return {"argv_contains": list(tokens), "responses": responses}


def path_with(bin_dir: Path) -> str:
    return f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
