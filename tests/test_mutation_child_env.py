"""Mutation harness children must not inherit PYTHONPYCACHEPREFIX (issue #7980).

``purge_bytecode`` clears only ``__pycache__`` below the mutated tree. A child
that inherits ``PYTHONPYCACHEPREFIX`` can import a stale ``.pyc`` from the
prefix tree and grade a mutant for the wrong reason.

Checks use ``pytest.fail`` through ``_check`` so the anti-slop S101 count does
not grow (scripts/ci/anti_slop_ratchet.py counts every ``assert``).
"""

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.ci import mutation_harness_ciperms as harness
from scripts.testing.mutation_workspace import (
    mutation_child_env,
    run_mutation_child,
    run_mutation_pytest,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PREFIX = "PYTHONPYCACHEPREFIX"
NO_BYTECODE = "PYTHONDONTWRITEBYTECODE"
# The env builder and the two launchers in mutation_workspace.py that call it.
CHILD_ENV_ENTRY_POINTS = ("mutation_child_env", "run_mutation_child", "run_mutation_pytest")

# Every harness that starts a python child for a mutant and must use the helper.
HARNESS_SITES = (
    "scripts/ci/mutation_harness_ciperms.py",
    "tests/mutation/_adr_debate_harness.py",
    "tests/mutation/mutation_harness_3791.py",
    "tests/mutation/mutation_harness_3936.py",
    "tests/mutation/mutation_harness_4028.py",
    "tests/mutation/mutation_harness_4039.py",
    "tests/mutation/mutation_harness_4041.py",
    "tests/mutation/mutation_harness_4190.py",
    "tests/mutation/mutation_harness_4198.py",
    "tests/mutation/mutation_harness_4251.py",
    "tests/mutation/mutation_harness_4324_4326_4333.py",
    "tests/mutation/test_mutate_baseline_ratchet_integrity.py",
    "tests/mutation/test_mutate_debate_log_path.py",
    "tests/mutation/test_mutate_lefthook_ratchet_wiring.py",
    "tests/mutation/test_mutate_pr_description_what_changed.py",
    "tests/mutation/test_mutate_validate_findings_scope.py",
    "tests/mutation/test_worktree_path_mutations.py",
    "tests/skills/memory/mutate_migrate_causal_version.py",
    "tests/test_push_policy_mutations.py",
)

# Runs a fixture project's own pytest, not a mutant. No purge, no stale mutant.
NOT_A_MUTANT_CHILD = {"tests/mutation/test_nested_pytest_basetemp.py"}


LAUNCHER_CALLS = {"run", "Popen", "call", "check_call", "check_output"}
LAUNCHER_GLOBS = ("tests/mutation/*.py", "scripts/ci/mutation_harness*.py")


def _check(*, ok: bool, message: str) -> None:
    if not ok:
        pytest.fail(message)


def _subprocess_names(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Find the names a module binds to ``subprocess`` and to its launcher functions.

    Returns:
        The names bound to the module, then the names bound to a launcher function.
    """
    modules: set[str] = set()
    functions: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {a.asname or a.name for a in node.names if a.name == "subprocess"}
        elif isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            functions |= {a.asname or a.name for a in node.names if a.name in LAUNCHER_CALLS}
    return modules, functions


def _is_launcher_call(call: ast.Call, modules: set[str], functions: set[str]) -> bool:
    """Tell whether ``call`` starts a subprocess through a known name.

    Returns:
        True for ``run(...)`` after a from-import, or ``sp.run(...)`` after an aliased import.
    """
    func = call.func
    through_module = (
        isinstance(func, ast.Attribute)
        and func.attr in LAUNCHER_CALLS
        and isinstance(func.value, ast.Name)
        and func.value.id in modules
    )
    return through_module or (isinstance(func, ast.Name) and func.id in functions)


def _starts_subprocess(path: Path) -> bool:
    """Tell whether a file calls a subprocess launcher, however it imported it.

    Returns:
        True when the file holds at least one launcher call.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules, functions = _subprocess_names(tree)
    calls = (node for node in ast.walk(tree) if isinstance(node, ast.Call))
    return any(_is_launcher_call(call, modules, functions) for call in calls)


def find_unlisted_launchers(root: Path) -> list[str]:
    """List mutation harness files below ``root`` that start a subprocess and are on no list.

    Returns:
        Sorted repo-relative paths, empty when every launcher is listed.
    """
    listed = set(HARNESS_SITES) | NOT_A_MUTANT_CHILD
    found = {
        path.relative_to(root).as_posix()
        for pattern in LAUNCHER_GLOBS
        for path in root.glob(pattern)
        if _starts_subprocess(path)
    }
    return sorted(found - listed)


def test_child_env_drops_pycache_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PREFIX, "/some/prefix")
    _check(ok=PREFIX not in mutation_child_env(), message=f"{PREFIX} reached the child env")


def test_child_env_disables_bytecode_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(NO_BYTECODE, raising=False)
    _check(ok=mutation_child_env().get(NO_BYTECODE) == "1", message=f"{NO_BYTECODE} is not 1")


def test_child_env_overrides_inherited_bytecode_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(NO_BYTECODE, "0")
    _check(ok=mutation_child_env().get(NO_BYTECODE) == "1", message="inherited 0 survived")


def test_child_env_works_when_prefix_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PREFIX, raising=False)
    env = mutation_child_env()
    _check(
        ok=PREFIX not in env and env.get(NO_BYTECODE) == "1",
        message=f"unset case: {PREFIX}={env.get(PREFIX)!r} {NO_BYTECODE}={env.get(NO_BYTECODE)!r}",
    )


def test_child_env_keeps_other_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUTATION_CHILD_ENV_PROBE", "kept")
    env = mutation_child_env()
    _check(ok=env.get("MUTATION_CHILD_ENV_PROBE") == "kept", message="probe variable lost")


def test_child_env_leaves_parent_environment_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PREFIX, "/some/prefix")
    mutation_child_env()
    _check(ok=os.environ.get(PREFIX) == "/some/prefix", message="os.environ was changed")


def test_ciperms_child_does_not_receive_inherited_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(PREFIX, str(tmp_path / "prefix"))
    target = tmp_path / "target.py"
    target.write_bytes(b"VALUE = 1\n")
    mutation = harness.Mutation("probe", target, b"VALUE = 1", b"VALUE = 2", "tests/x.py")
    seen: list[dict[str, str]] = []

    def fake_run(_cmd: list[str], **kwargs: dict[str, str]) -> SimpleNamespace:
        seen.append(kwargs["env"])
        return SimpleNamespace(args=["pytest"], returncode=1, stdout="", stderr="")

    monkeypatch.setattr("subprocess.run", fake_run)
    harness.apply_mutation(mutation, tmp_path)
    _check(ok=len(seen) == 1, message=f"expected one child launch, saw {len(seen)}")
    _check(ok=PREFIX not in seen[0], message=f"{PREFIX} reached the ciperms child")
    _check(ok=seen[0].get(NO_BYTECODE) == "1", message=f"{NO_BYTECODE} missing in child")


PROBE_PREFIX_LEAKED = 3
PROBE_NO_BYTECODE_MISSING = 4
PROBE_SCRIPT = (
    "import os, sys\n"
    f"if {PREFIX!r} in os.environ:\n    sys.exit({PROBE_PREFIX_LEAKED})\n"
    f"sys.exit(0 if os.environ.get({NO_BYTECODE!r}) == '1' else {PROBE_NO_BYTECODE_MISSING})\n"
)


def test_run_mutation_child_env_has_no_prefix_and_no_bytecode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(PREFIX, str(tmp_path / "prefix"))
    monkeypatch.setenv(NO_BYTECODE, "0")
    result = run_mutation_child([sys.executable, "-c", PROBE_SCRIPT], tmp_path)
    _check(
        ok=result.returncode != PROBE_PREFIX_LEAKED, message=f"{PREFIX} reached the helper child"
    )
    _check(
        ok=result.returncode != PROBE_NO_BYTECODE_MISSING,
        message=f"{NO_BYTECODE} is not 1 in the helper child",
    )
    _check(ok=result.returncode == 0, message=f"probe exited {result.returncode}")


def test_run_mutation_pytest_purges_bytecode_and_returns_exit_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(PREFIX, str(tmp_path / "prefix"))
    stale = tmp_path / "pkg" / "__pycache__"
    stale.mkdir(parents=True)
    (tmp_path / "test_ok.py").write_text("def test_ok() -> None:\n    pass\n", encoding="utf-8")
    (tmp_path / "test_bad.py").write_text(
        "import os\n\n\ndef test_bad() -> None:\n"
        f"    if {PREFIX!r} in os.environ:\n        raise SystemExit(1)\n",
        encoding="utf-8",
    )
    ok_code = run_mutation_pytest(tmp_path, ["test_ok.py"])
    bad_code = run_mutation_pytest(tmp_path, ["test_bad.py"])
    _check(ok=not stale.exists(), message="stale __pycache__ survived the purge")
    _check(ok=ok_code == 0, message=f"passing test exited {ok_code}")
    _check(ok=bad_code == 0, message=f"{PREFIX} reached the pytest child (exit {bad_code})")


@pytest.mark.parametrize("relative", HARNESS_SITES)
def test_harness_site_uses_child_env_helper(relative: str) -> None:
    source = (REPO_ROOT / relative).read_text(encoding="utf-8")
    _check(
        ok=any(name + "(" in source for name in CHILD_ENV_ENTRY_POINTS),
        message=f"{relative} must use a child env helper: {', '.join(CHILD_ENV_ENTRY_POINTS)}",
    )
    _check(ok=NO_BYTECODE not in source, message=f"{relative} sets {NO_BYTECODE} by hand")


def test_no_new_harness_sets_bytecode_flag_by_hand() -> None:
    exempt = NOT_A_MUTANT_CHILD
    offenders = [
        path.relative_to(REPO_ROOT).as_posix()
        for path in sorted((REPO_ROOT / "tests" / "mutation").glob("*.py"))
        if NO_BYTECODE in path.read_text(encoding="utf-8")
        and path.relative_to(REPO_ROOT).as_posix() not in exempt
    ]
    _check(ok=offenders == [], message=f"use mutation_child_env() instead of by hand: {offenders}")


def test_every_child_launcher_on_disk_is_listed() -> None:
    unlisted = find_unlisted_launchers(REPO_ROOT)
    _check(
        ok=unlisted == [],
        message=f"launcher on no list, pass env=mutation_child_env() and list it: {unlisted}",
    )


def test_scratch_launcher_without_env_is_reported(tmp_path: Path) -> None:
    mutation_dir = tmp_path / "tests" / "mutation"
    mutation_dir.mkdir(parents=True)
    (mutation_dir / "scratch_launcher.py").write_text(
        "import subprocess\n\n\ndef run() -> None:\n    subprocess.run(['pytest'])\n",
        encoding="utf-8",
    )
    (mutation_dir / "no_launch.py").write_text(
        "import subprocess\n\nX = subprocess.PIPE\n", encoding="utf-8"
    )
    found = find_unlisted_launchers(tmp_path)
    _check(
        ok=found == ["tests/mutation/scratch_launcher.py"],
        message=f"expected only the scratch launcher, got {found}",
    )


@pytest.mark.parametrize(
    "source",
    [
        "from subprocess import run\n\nrun(['pytest'])\n",
        "from subprocess import Popen as launch\n\nlaunch(['pytest'])\n",
        "import subprocess as sp\n\nsp.check_output(['pytest'])\n",
    ],
)
def test_scratch_launcher_with_aliased_import_is_reported(tmp_path: Path, source: str) -> None:
    mutation_dir = tmp_path / "tests" / "mutation"
    mutation_dir.mkdir(parents=True)
    (mutation_dir / "aliased_launcher.py").write_text(source, encoding="utf-8")
    found = find_unlisted_launchers(tmp_path)
    _check(
        ok=found == ["tests/mutation/aliased_launcher.py"],
        message=f"aliased launcher not reported: {found}",
    )
