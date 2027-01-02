"""The pre-commit Markdown lint starts without the gate imports and without npx."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "validation"))

import checks_tooling
import staged_markdown_lint

from tests.lib.expectations import expect, expect_equal
from tests.lib.python_process import run_python

PACKAGE = "markdownlint-cli2@0.23.1"


def _install(cache: Path, folder: str, version: str) -> Path:
    package = cache / "_npx" / folder / "node_modules" / "markdownlint-cli2"
    package.mkdir(parents=True)
    program = {"markdownlint-cli2": "bin.mjs"}
    manifest = {"name": "markdownlint-cli2", "version": version, "bin": program}
    (package / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
    (package / "bin.mjs").write_text("", encoding="utf-8")
    return package


@pytest.fixture
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("npm_config_cache", str(tmp_path))
    monkeypatch.setattr(staged_markdown_lint.shutil, "which", lambda name: f"/bin/{name}")
    return tmp_path


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["--markdown-lint-only", "--", "a.md", "b c.md"], ["a.md", "b c.md"]),
        (["--markdown-lint-only", "--"], None),
        (["--markdown-lint-only", "a.md"], None),
        (["--markdown-lint-only", "--quick", "--", "a.md"], None),
        (["--quick"], None),
        ([], None),
    ],
)
def test_only_the_exact_hook_call_takes_the_fast_path(
    argv: list[str], expected: list[str] | None
) -> None:
    expect_equal(staged_markdown_lint.staged_files(argv), expected)


@pytest.mark.parametrize(
    ("failed", "skip_autofix", "code", "calls"),
    [
        ("", "1", 0, ["lint", "links"]),
        ("links", "1", 1, ["lint", "links"]),
        ("lint", "1", 1, ["lint", "links"]),
        ("links", "", 0, ["lint"]),
        ("lint", "", 1, ["lint"]),
    ],
)
def test_links_run_here_only_when_no_fixer_runs(
    monkeypatch: pytest.MonkeyPatch, failed: str, skip_autofix: str, code: int, calls: list[str]
) -> None:
    monkeypatch.setenv("SKIP_AUTOFIX", skip_autofix)
    seen: list[str] = []

    def check(name: str) -> staged_markdown_lint.Check:
        def answer(*_: Path | list[str]) -> bool:
            seen.append(name)
            return name != failed

        return answer

    result = staged_markdown_lint.lint(REPO_ROOT, ["a.md"], check("lint"), check("links"))

    expect_equal(result, code)
    expect_equal(seen, calls)


def test_the_cached_linter_has_the_exact_pinned_version(cache: Path) -> None:
    _install(cache, "a-old", "0.22.1")
    pinned = _install(cache, "b-pinned", "0.23.1")
    _install(cache, "c-new", "0.25.0")

    runner = staged_markdown_lint.cached_runner(PACKAGE)

    expect_equal(runner, ("/bin/node", str(pinned / "bin.mjs")))


def test_another_version_is_never_used(cache: Path) -> None:
    _install(cache, "a-old", "0.22.1")

    expect_equal(staged_markdown_lint.cached_runner(PACKAGE), None)


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"version": "0.23.1"}'])
def test_a_broken_package_is_not_used(cache: Path, text: str) -> None:
    package = _install(cache, "broken", "0.23.1")
    (package / "package.json").write_text(text, encoding="utf-8")

    expect_equal(staged_markdown_lint.cached_runner(PACKAGE), None)


def test_a_package_without_its_program_is_not_used(cache: Path) -> None:
    (_install(cache, "half", "0.23.1") / "bin.mjs").unlink()

    expect_equal(staged_markdown_lint.cached_runner(PACKAGE), None)


def test_no_node_means_no_cached_linter(cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(cache, "pinned", "0.23.1")
    monkeypatch.setattr(staged_markdown_lint.shutil, "which", lambda *_: None)

    expect_equal(staged_markdown_lint.cached_runner(PACKAGE), None)


@pytest.mark.parametrize("program", ["the cached linter", "npx"])
def test_the_hook_lints_with_the_cached_linter_or_with_npx(
    cache: Path, monkeypatch: pytest.MonkeyPatch, program: str
) -> None:
    monkeypatch.delenv("SKIP_AUTOFIX", raising=False)
    runner = ["npx", checks_tooling.MARKDOWNLINT_CLI2_PACKAGE]
    if program != "npx":
        _, _, version = checks_tooling.MARKDOWNLINT_CLI2_PACKAGE.rpartition("@")
        runner = ["/bin/node", str(_install(cache, "pinned", version) / "bin.mjs")]
    commands: list[list[str]] = []

    def fail_lint(command: list[str], **_: Path) -> tuple[int, str, str]:
        commands.append(command)
        return 1, "a.md:1 MD041", ""

    monkeypatch.setattr(checks_tooling, "_run_subprocess", fail_lint)

    expect_equal(staged_markdown_lint.run(REPO_ROOT, ["a.md"]), 1)
    expect_equal(commands, [[*runner, "--fix", "--", "a.md"]])


def test_the_hook_call_imports_no_gate() -> None:
    """The gate imports cost more time than the lint of one file."""
    script = "scripts/validation/pre_pr.py"
    call = ["-X", "importtime", script, "--markdown-lint-only", "--", "no-file.md"]
    # Without programs on PATH the lint fails at once, which is all this test needs.
    result = run_python(*call, cwd=REPO_ROOT, env={"PATH": ""})

    modules = {line.rpartition("|")[2].strip() for line in result.stderr.splitlines()}
    expect_equal(result.returncode, 1)
    expect("checks_tooling" in modules, "the lint did not start")
    expect_equal(modules & {"pre_pr_sequence", "pre_pr_jobs", "active_plan_closeout"}, set())
