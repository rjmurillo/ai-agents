"""Contract tests for the real pinned JS/TS anti-slop rules."""

from __future__ import annotations

import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

from scripts.ci import anti_slop_typescript as lint
from scripts.ci.count_ratchet import git_environment


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(
        ["git", "init", "-q", str(tmp_path)],
        env=git_environment(),
        capture_output=True,
        check=True,
    )
    return tmp_path


@pytest.fixture
def oxlint() -> None:
    if not lint._OXLINT.is_file() or shutil.which("node") is None:
        pytest.skip("Install the locked anti-slop Node tooling to run this integration test")


def _write(repo: Path, name: str, source: str, *, track: bool = True) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source), encoding="utf-8")
    if track:
        subprocess.run(
            ["git", "add", "--", name],
            cwd=repo,
            env=git_environment(),
            capture_output=True,
            check=True,
        )


def test_every_configured_rule_can_report(repo: Path, oxlint: None) -> None:
    _write(
        repo,
        "packages/ai-agents-cli/src/wrong-name.ts",
        """
        const items = [1, 2];
        items.filter(Boolean).map(String);
        items.reduce((acc, item) => acc.concat(item), []);
        items.reduce((acc, item) => [...acc, item], []);
        const original = { id: "first" };
        const widened: unknown = original;
        const parsed = widened as { id: string };
        const chained = original as unknown as { id: string };
        type Raw = unknown;
        type Bag = Record<string, unknown>;
        function leak(): unknown { return readRaw(); }
        function acceptUnknown(input: unknown) { return input; }
        function acceptObject(input: object) { return input; }
        const isString = typeof original === "string";
        const shape = {};
        const props = {...(flag ? {id: 1} : {})};
        Reflect.apply(String, null, [1]);
        Reflect.get(original, "id");
        jest.mock("./module", () => ({}));
        function fail() { logError("error"); throw new Error("error"); }
        logInfo(`Value ${original.id}`);
        export const differentName = () => 1;
        export enum Direction { Left }
        export type Mode = "open" | "closed";
        export interface Data { id: string }
        export class ExampleError extends Error {}
        export function createMockThing() {}
        """,
    )
    _write(repo, "packages/ai-agents-cli/src/filename-wrong.ts", "export function actualName() {}")
    _write(repo, "test/empty.test.ts", "const value = 1;")

    counts = lint.scan(repo)

    assert len(counts) == 30
    assert all(count > 0 for count in counts.values()), counts


def test_tracked_scope_and_clean_upstream_code(repo: Path, oxlint: None) -> None:
    _write(repo, "packages/ai-agents-cli/src/example.ts", "function example() {}")
    _write(repo, "packages/ai-agents-cli/src/example.test.ts", 'test("example", () => {});')
    _write(repo, "src/claude/skills/skill-doctor/assets/pierre-diffs.js", "invalid ??? syntax")
    _write(repo, "untracked.ts", "Reflect.get(owner, key);", track=False)

    assert not any(lint.scan(repo).values())


def test_constants_filename_satisfies_both_factory_rules(repo: Path, oxlint: None) -> None:
    _write(repo, "packages/ai-agents-cli/src/constants.ts", 'export const VALUE = "hello";')

    counts = lint.scan(repo)

    assert counts["ts/factory/filename-match-export"] == 0
    assert counts["ts/factory/constants-file-organization"] == 0


def test_untracked_test_does_not_hide_missing_test(repo: Path, oxlint: None) -> None:
    _write(repo, "packages/ai-agents-cli/src/example.ts", "export function example() {}")
    _write(repo, "packages/ai-agents-cli/src/example.test.ts", "", track=False)

    assert lint.scan(repo)["ts/factory/require-test-files"] == 1


def test_flat_test_directory_does_not_satisfy_colocation(repo: Path, oxlint: None) -> None:
    _write(repo, "packages/ai-agents-cli/src/example.ts", "export function example() {}")
    _write(repo, "packages/ai-agents-cli/tests/example.test.ts", 'test("example", () => {});')

    assert lint.scan(repo)["ts/factory/require-test-files"] == 1


def test_runtime_code_without_exports_requires_test(repo: Path, oxlint: None) -> None:
    _write(repo, "packages/ai-agents-cli/scripts/internal.ts", "console.log(1);")

    assert lint.scan(repo)["ts/factory/require-test-files"] == 1


def test_checkout_config_cannot_disable_pinned_rules(repo: Path, oxlint: None) -> None:
    _write(repo, "source.ts", "Reflect.get(owner, key);")
    _write(repo, ".oxlintrc.json", '{"rules":{"anti-slop/no-reflect-get":"off"}}')

    assert lint.scan(repo)["ts/anti-slop/no-reflect-get"] == 1


def test_local_boundary_comment_does_not_change_upstream_rule(repo: Path, oxlint: None) -> None:
    _write(
        repo,
        "raw.ts",
        """
        // BOUNDARY: Return value comes from external input.
        function raw(): unknown {
          const unrelated: unknown = { id: 1 };
          return JSON.parse("{}");
        }
        """,
    )

    counts = lint.scan(repo)

    assert counts["ts/anti-slop/no-known-value-widening"] == 1
    assert counts["ts/anti-slop/no-unknown-returns"] == 1


def test_rejects_inline_disable_directives(repo: Path, oxlint: None) -> None:
    directive = "// oxlint-disable\nReflect.get(owner, key);"
    _write(repo, "hidden.ts", directive)

    with pytest.raises(RuntimeError, match="Inline Oxlint/ESLint disable directive"):
        lint.scan(repo)


def test_disable_directive_inside_string_is_not_a_comment(repo: Path, oxlint: None) -> None:
    _write(repo, "document.js", 'const text = "// oxlint-disable";')

    assert not any(lint.scan(repo).values())


def test_invalid_source_fails_closed(repo: Path, oxlint: None) -> None:
    _write(repo, "broken.ts", "invalid ??? syntax")

    with pytest.raises(RuntimeError, match="Oxlint"):
        lint.scan(repo)


def test_empty_scope_needs_no_node_modules(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lint, "_OXLINT", repo / "missing")

    counts = lint.scan(repo)

    assert len(counts) == 30
    assert not any(counts.values())


def test_missing_tool_fails_closed(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(repo, "source.ts", "const value = 1;")
    monkeypatch.setattr(lint, "_OXLINT", repo / "missing")

    with pytest.raises(RuntimeError, match="npm ci --prefix scripts/ci/anti_slop_ts"):
        lint.scan(repo)


def test_redirected_tracked_source_is_rejected(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(repo, "source.ts", "const value = 1;")
    monkeypatch.setattr(lint, "find_symlinked_component", lambda path, _root: path)

    with pytest.raises(RuntimeError, match="not a regular in-tree file"):
        lint._check_input(repo, ["source.ts"])
