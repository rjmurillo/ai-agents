"""Tests for `.claude/skills/chestertons-fence/scripts/investigate.py`.

Security-critical: locks the M7 `run_git` verb allowlist and transport-
flag denylist that block git argv-level RCE vectors (`--upload-pack=`,
`--exec=`). Without these tests, a future contributor could relax the
allowlist or swap the order of checks and silently re-introduce the
class of bug.

The CLI scenarios at the end (issue #8091) run the script in a subprocess with
both plugin-root variables removed or set on purpose, so the result does not
depend on the host.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from tests.ci.count_ratchet_git_harness import commit_all, git_checked, init_repo
from tests.e2e.hermes_runtime import run
from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_DIR = REPO_ROOT / ".claude" / "skills" / "chestertons-fence" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import investigate

# ADR encoding --------------------------------------------------------------


def test_find_related_adrs_reads_utf8_explicitly(tmp_path: Path, monkeypatch) -> None:
    adr_dir = tmp_path / ".project-toolkit" / "architecture"
    adr_dir.mkdir(parents=True)
    adr_file = adr_dir / "ADR-999-utf8.md"
    adr_file.write_text(
        "# ADR-999: UTF-8 ”quote”\n\nReferences target_component.py.\n",
        encoding="utf-8",
    )
    original_read_text = Path.read_text

    def read_text_with_cp1252_default(path: Path, encoding=None, **kwargs):
        return original_read_text(path, encoding=encoding or "cp1252", **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text_with_cp1252_default)
    monkeypatch.chdir(tmp_path)

    related_adrs = investigate.find_related_adrs("target_component.py")

    assert related_adrs == ["ADR-999-utf8.md: ADR-999: UTF-8 ”quote”"]


def test_generate_report_reads_template_utf8_explicitly(tmp_path: Path, monkeypatch) -> None:
    skill_dir = tmp_path / "chestertons-fence"
    template_dir = skill_dir / "templates"
    template_dir.mkdir(parents=True)
    template_path = template_dir / "chestertons-fence-investigation.md"
    template_path.write_text(
        "# Report for [Component/System Name]: café “quote”\n",
        encoding="utf-8",
    )
    script_path = skill_dir / "scripts" / "investigate.py"
    script_path.parent.mkdir()
    monkeypatch.setattr(investigate, "__file__", str(script_path))
    original_read_text = Path.read_text

    def read_text_with_cp1252_default(path: Path, encoding=None, **kwargs):
        return original_read_text(path, encoding=encoding or "cp1252", **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text_with_cp1252_default)

    report = investigate.generate_report(
        investigate.InvestigationResult("target.py", "test template encoding")
    )

    assert "# Report for target.py: café “quote”" in report


def test_main_reports_invalid_utf8_adr_path(tmp_path: Path, monkeypatch, capsys) -> None:
    adr_dir = tmp_path / ".project-toolkit" / "architecture"
    adr_dir.mkdir(parents=True)
    adr_file = adr_dir / "ADR-999-invalid.md"
    invalid_content = b"# Invalid UTF-8\n\nReferences target.py.\n\xff"
    adr_file.write_bytes(invalid_content)
    with pytest.raises(UnicodeDecodeError) as expected_error:
        invalid_content.decode("utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "investigate.py",
            "--target",
            "target.py",
            "--change",
            "test invalid ADR",
            "--format",
            "json",
        ],
    )

    exit_code = investigate.main()

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert str(adr_file.relative_to(tmp_path)) in captured.err
    assert "UTF-8" in captured.err
    assert str(expected_error.value) in captured.err


def test_main_reports_invalid_utf8_template_path(tmp_path: Path, monkeypatch, capsys) -> None:
    skill_dir = tmp_path / "chestertons-fence"
    template_dir = skill_dir / "templates"
    template_dir.mkdir(parents=True)
    template_path = template_dir / "chestertons-fence-investigation.md"
    template_path.write_bytes(b"# Invalid UTF-8\n\xff")
    script_path = skill_dir / "scripts" / "investigate.py"
    script_path.parent.mkdir()
    monkeypatch.setattr(investigate, "__file__", str(script_path))
    monkeypatch.setattr(
        investigate,
        "investigate",
        lambda target, change: investigate.InvestigationResult(target, change),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "investigate.py",
            "--target",
            "target.py",
            "--change",
            "test invalid template",
        ],
    )

    exit_code = investigate.main()

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert str(template_path) in captured.err
    assert "UTF-8" in captured.err


def test_find_related_adrs_returns_empty_without_adr_directory(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    assert investigate.find_related_adrs("target.py") == []


# Allowlist enforcement -----------------------------------------------------


@pytest.mark.parametrize(
    "verb",
    ["log", "grep", "show", "diff", "rev-parse", "rev-list", "ls-files", "cat-file"],
)
def test_run_git_accepts_read_only_verbs(verb: str, monkeypatch) -> None:
    """All eight read-only verbs in the allowlist MUST pass validation."""
    captured: dict[str, list[str]] = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        return type("R", (), {"stdout": "ok\n", "returncode": 0})()

    monkeypatch.setattr(investigate.subprocess, "run", fake_run)
    investigate.run_git([verb])
    assert captured["args"][0] == "git"
    assert captured["args"][1] == verb


@pytest.mark.parametrize(
    "verb",
    ["push", "fetch", "pull", "reset", "rebase", "merge", "clone", "rm", "config"],
)
def test_run_git_rejects_destructive_verbs(verb: str) -> None:
    """Destructive verbs MUST raise ValueError -- the allowlist is the gate."""
    with pytest.raises(ValueError, match="not in allowlist"):
        investigate.run_git([verb])


def test_run_git_rejects_empty_args() -> None:
    with pytest.raises(ValueError, match="not in allowlist"):
        investigate.run_git([])


# Transport-flag denylist ---------------------------------------------------


@pytest.mark.parametrize(
    "flag",
    [
        "--upload-pack=evil",
        "--exec=evil",
        "--upload-pack=/tmp/evil",
        "--exec=$(rm -rf /)",
    ],
)
def test_run_git_rejects_transport_flag_anywhere(flag: str) -> None:
    """`--upload-pack=` and `--exec=` are git's two argv-RCE vectors.

    They must be rejected even when nested mid-args (after the verb).
    """
    with pytest.raises(ValueError, match="forbidden git option"):
        investigate.run_git(["log", flag])


def test_run_git_accepts_safe_flags(monkeypatch) -> None:
    """Non-transport flags MUST pass through unchanged."""
    monkeypatch.setattr(
        investigate.subprocess,
        "run",
        lambda args, **kw: type("R", (), {"stdout": "", "returncode": 0})(),
    )
    investigate.run_git(["log", "--oneline", "-n", "5", "--", "README.md"])


# Allowlist boundary --------------------------------------------------------


def test_run_git_allowlist_is_frozen() -> None:
    """The allowlist constant MUST be immutable (frozenset, not list/set)."""
    assert isinstance(investigate._GIT_FLAG_ALLOWLIST, frozenset)
    # Defense: ensure no destructive verbs slipped in.
    forbidden = {"push", "fetch", "pull", "reset", "rebase", "merge", "clone", "rm"}
    assert forbidden.isdisjoint(investigate._GIT_FLAG_ALLOWLIST)


SCRIPT = REPO_ROOT / "src/claude/skills/chestertons-fence/scripts/investigate.py"
PLUGIN_ROOT_VARS = ("COPILOT_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")
STANDALONE_LAYOUTS = ("lib-absent", "lib-without-helper")


def _run_script(script: Path, target: str, cwd: Path, **plugin_roots: str):
    env = {key: value for key, value in os.environ.items() if key not in PLUGIN_ROOT_VARS}
    options = ["--target", target, "--change", "refactor", "--format", "json"]
    return run([sys.executable, script, *options], env | plugin_roots, cwd=cwd)


def _dependents(target: str, repo: Path) -> list[str]:
    result = _run_script(SCRIPT, target, repo)
    expect_equal(result.returncode, 0)
    dependents: list[str] = json.loads(result.stdout)["dependents"]
    return dependents


# A copy of the script outside its plugin. "lib-without-helper" has a lib/
# directory above it that belongs to something else, as /lib does on Linux.
def _standalone_copy(base: Path, layout: str) -> Path:
    script = base / "plugin" / "skills" / "cf" / "scripts" / "investigate.py"
    script.parent.mkdir(parents=True)
    if layout == "lib-without-helper":
        (base / "plugin" / "lib").mkdir()
    shutil.copyfile(SCRIPT, script)
    return script


# A plugin root whose path helper rejects every target with its own message,
# so a test can tell which helper the script loaded.
def _plugin_root_with_stub_guard(base: Path) -> Path:
    package = base / "stub" / "lib" / "hook_utilities"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "path_safety.py").write_text(
        "def validate_path_no_traversal(path, context='path'):\n"
        "    raise PermissionError('stub guard')\n",
        encoding="utf-8",
    )
    return base / "stub"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    init_repo(root)
    git_checked(root, "config", "commit.gpgsign", "false")
    (root / "helper.js").write_text("export function helper() {}\n", encoding="utf-8")
    commit_all(root, "init")
    return root


@pytest.fixture
def outside(tmp_path: Path, repo: Path) -> Path:
    directory = tmp_path / "outside"
    directory.mkdir()
    (directory / "secret.txt").write_text("secret\n", encoding="utf-8")
    try:
        (repo / "link").symlink_to(directory, target_is_directory=True)
    except OSError:
        pytest.skip("this host cannot create symlinks")
    return directory


@pytest.mark.parametrize("layout", STANDALONE_LAYOUTS)
def test_standalone_copy_investigates_a_valid_target(
    layout: str, tmp_path: Path, repo: Path
) -> None:
    result = _run_script(_standalone_copy(tmp_path, layout), "helper.js", repo)

    expect_equal(result.returncode, 0)
    expect_equal(json.loads(result.stdout)["origin"]["message"], "init")


@pytest.mark.parametrize("variable", PLUGIN_ROOT_VARS)
@pytest.mark.parametrize("content", ["lib", "docs"])
@pytest.mark.parametrize("layout", ["installed", "lib-absent"])
def test_plugin_root_without_the_helper_does_not_crash(
    variable: str, content: str, layout: str, tmp_path: Path, repo: Path
) -> None:
    script = SCRIPT if layout == "installed" else _standalone_copy(tmp_path, layout)
    foreign = tmp_path / "foreign"
    (foreign / content).mkdir(parents=True)

    result = _run_script(script, "helper.js", repo, **{variable: str(foreign)})

    expect_equal((result.returncode, result.stderr), (0, ""))


@pytest.mark.parametrize("variable", PLUGIN_ROOT_VARS)
def test_standalone_copy_uses_the_helper_from_the_plugin_root(
    variable: str, tmp_path: Path, repo: Path
) -> None:
    script = _standalone_copy(tmp_path, "lib-absent")
    root = _plugin_root_with_stub_guard(tmp_path)

    result = _run_script(script, "helper.js", repo, **{variable: str(root)})

    expect_equal((result.returncode, result.stderr), (1, "Error: stub guard\n"))


@pytest.mark.parametrize("variable", PLUGIN_ROOT_VARS)
def test_foreign_plugin_root_cannot_replace_the_installed_helper(
    variable: str, tmp_path: Path, repo: Path
) -> None:
    root = _plugin_root_with_stub_guard(tmp_path)

    result = _run_script(SCRIPT, "helper.js", repo, **{variable: str(root)})

    expect_equal((result.returncode, result.stderr), (0, ""))


def test_script_at_the_filesystem_root_does_not_crash(repo: Path) -> None:
    code = (
        "import sys; from pathlib import Path; path = sys.argv[1]; "
        "source = Path(path).read_text(encoding='utf-8'); "
        "sys.argv = ['investigate.py', '--target', 'helper.js', '--change', 'x']; "
        "scope = {'__name__': 'shallow', '__file__': str(Path(Path.cwd().anchor, 'i.py'))}; "
        "sys.modules['shallow'] = type(sys)('shallow'); "
        "exec(compile(source, path, 'exec'), scope); sys.exit(scope['main']())"
    )
    env = {key: value for key, value in os.environ.items() if key not in PLUGIN_ROOT_VARS}

    result = run([sys.executable, "-c", code, SCRIPT], env, cwd=repo)

    expect_equal((result.returncode, result.stderr), (0, ""))


@pytest.mark.usefixtures("outside")
@pytest.mark.parametrize("layout", ["installed", *STANDALONE_LAYOUTS])
@pytest.mark.parametrize("target", ["../secret.txt", "sub/../../secret.txt", "link/secret.txt"])
def test_traversal_target_exits_1_without_a_report(
    layout: str, target: str, tmp_path: Path, repo: Path
) -> None:
    script = SCRIPT if layout == "installed" else _standalone_copy(tmp_path, layout)

    result = _run_script(script, target, repo)

    expect_equal((result.returncode, result.stdout), (1, ""))
    prefix = "Error: Path traversal attempt detected in target:"
    expect(result.stderr.startswith(prefix), result.stderr)


@pytest.mark.parametrize(
    "target",
    ["helper.js", "missing.js", "a..b.js", "../x", "/etc/../x", "link/secret.txt", "OUTSIDE"],
)
def test_standalone_guard_matches_the_shared_helper(
    target: str, tmp_path: Path, repo: Path, outside: Path
) -> None:
    if target == "OUTSIDE":
        target = str(outside / "secret.txt")
    installed = _run_script(SCRIPT, target, repo)
    standalone = _run_script(_standalone_copy(tmp_path, "lib-absent"), target, repo)

    expect_equal(
        (standalone.returncode, standalone.stdout, standalone.stderr),
        (installed.returncode, installed.stdout, installed.stderr),
    )


@pytest.mark.parametrize(
    "extension",
    [
        "js",
        "jsx",
        "ts",
        "tsx",
        "sh",
        "mjs",
        "cjs",
        "go",
        "rs",
        "java",
        "cs",
        "rb",
        "md",
        "py",
        "ps1",
        "yml",
        "yaml",
        "bash",
        "psm1",
        "c",
        "cc",
        "cpp",
        "h",
        "hpp",
        "kt",
        "php",
        "swift",
    ],
)
def test_dependents_include_source_files(extension: str, repo: Path) -> None:
    consumer = f"consumer.{extension}"
    (repo / consumer).write_text("uses helper\n", encoding="utf-8")
    commit_all(repo, "add consumer")

    expect_equal(_dependents("helper.js", repo), [consumer])


@pytest.mark.parametrize("name", ["run-log.jsonl", "data.json", "unrelated.js"])
def test_dependents_exclude_data_files_and_non_references(name: str, repo: Path) -> None:
    text = "nothing here\n" if name == "unrelated.js" else '{"note": "helper"}\n'
    (repo / name).write_text(text, encoding="utf-8")
    commit_all(repo, "add file")

    expect_equal(_dependents("helper.js", repo), [])


@pytest.mark.parametrize("prefix", ["", "./", "ABSOLUTE"])
def test_dependents_never_list_the_target_itself(prefix: str, repo: Path) -> None:
    target = str(repo / "helper.js") if prefix == "ABSOLUTE" else f"{prefix}helper.js"

    expect_equal(_dependents(target, repo), [])
