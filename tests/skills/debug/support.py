"""Drive the debug record script in real git repositories."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from types import ModuleType

SCRIPTS = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "debug" / "scripts"
SCRIPT = SCRIPTS / "debug_record.py"
SIGNATURE = "BOOM"
CHECK = [sys.executable, "check.py"]
BROKEN = "print('BOOM')\nraise SystemExit(1)\n"
FIXED = "print('ok')\n"
RECORD = Path(".project-toolkit", "scratch", "debug", "record.json")
CALL_SECONDS = 120.0

OK, EVIDENCE, USAGE = 0, 1, 2


def load_script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"debug_skill_{name}", SCRIPTS / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


process = load_script("debug_process")


class Done:
    """One finished call, with text streams."""

    def __init__(self, argv: list[str], cwd: Path) -> None:
        done = process.run_tool(argv, CALL_SECONDS, cwd, None)
        self.returncode = done.code
        self.stdout = done.out.decode("utf-8", "replace").replace("\r\n", "\n")
        self.stderr = done.err.decode("utf-8", "replace").replace("\r\n", "\n")


def expect_in(part: str, text: str) -> None:
    expect(part in text, f"{part!r} is not in: {text}")


def git(repo: Path, *args: str) -> str:
    done = Done(["git", *args], repo)
    expect_equal(done.returncode, OK)
    return done.stdout.strip()


def call(repo: Path, *args: str) -> Done:
    return Done([sys.executable, str(SCRIPT), *args], repo)


def ok(repo: Path, *args: str) -> str:
    done = call(repo, *args)
    expect(done.returncode == OK, done.stdout + done.stderr)
    return done.stdout


def record(repo: Path) -> dict:
    return json.loads((repo / RECORD).read_text(encoding="utf-8"))


def start(repo: Path, signature: str = SIGNATURE) -> None:
    ok(repo, "start", "--expected", "ok", "--actual", "boom", "--signature", signature)


def prove_cause(repo: Path) -> None:
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "prints BOOM", "--if-false", "prints ok")
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    run_id = record(repo)["runs"][-1]["id"]
    ok(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", run_id)
    ok(repo, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", "check.py:1")


def reproduced(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)


def fix(repo: Path) -> None:
    ok(repo, "fix", "--change", "print ok", "--test", "check.py")
    (repo / "check.py").write_text(FIXED, encoding="utf-8")


def green(repo: Path) -> None:
    reproduced(repo)
    fix(repo)
    ok(repo, "run", "--as", "after", "--", *CHECK)
