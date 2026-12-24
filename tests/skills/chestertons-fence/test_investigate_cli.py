"""End-to-end CLI scenarios for the chestertons-fence `investigate.py` (issue #8091).

Each test runs the script in a subprocess with both plugin-root variables
removed or set on purpose, so the result does not depend on the host.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PLUGIN_ROOT = REPO_ROOT / "src" / "claude"
SCRIPT = PLUGIN_ROOT / "skills" / "chestertons-fence" / "scripts" / "investigate.py"
PLUGIN_ROOT_VARS = ("COPILOT_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")


def _run(
    script: Path, target: str, cwd: Path, **env_overrides: str
) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key not in PLUGIN_ROOT_VARS}
    env.update(env_overrides)
    return subprocess.run(
        [
            sys.executable,
            str(script),
            "--target",
            target,
            "--change",
            "refactor",
            "--format",
            "json",
        ],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, timeout=30)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repository that holds one committed file, helper.js."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test User")
    _git(root, "config", "commit.gpgsign", "false")
    (root / "helper.js").write_text("export function helper() {}\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "init")
    return root


def _standalone_copy(base: Path, layout: str) -> Path:
    """Copy the script outside its plugin, under the named directory layout."""
    if layout == "lib-absent":
        script = base / "plugin" / "skills" / "cf" / "scripts" / "investigate.py"
    elif layout == "lib-without-helper":
        script = base / "plugin" / "skills" / "cf" / "scripts" / "investigate.py"
        (base / "plugin" / "lib").mkdir(parents=True)
    else:
        raise ValueError(layout)
    script.parent.mkdir(parents=True)
    shutil.copyfile(SCRIPT, script)
    return script


STANDALONE_LAYOUTS = ("lib-absent", "lib-without-helper")


# Standalone lib fallback ----------------------------------------------------


@pytest.mark.parametrize("layout", STANDALONE_LAYOUTS)
def test_standalone_copy_investigates_a_valid_target(
    layout: str, tmp_path: Path, repo: Path
) -> None:
    result = _run(_standalone_copy(tmp_path, layout), "helper.js", repo)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["origin"]["message"] == "init"


@pytest.mark.parametrize("variable", PLUGIN_ROOT_VARS)
@pytest.mark.parametrize("root_has_lib", [True, False])
def test_plugin_root_without_the_helper_does_not_crash(
    variable: str, root_has_lib: bool, tmp_path: Path, repo: Path
) -> None:
    foreign = tmp_path / "foreign"
    (foreign / "lib" if root_has_lib else foreign).mkdir(parents=True)

    result = _run(SCRIPT, "helper.js", repo, **{variable: str(foreign)})

    assert result.returncode == 0, result.stderr


def _plugin_root_with_stub_guard(base: Path) -> Path:
    """A plugin root whose path helper rejects every target with its own message."""
    package = base / "stub" / "lib" / "hook_utilities"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "path_safety.py").write_text(
        "def validate_path_no_traversal(path, context='path'):\n"
        "    raise PermissionError('stub guard')\n",
        encoding="utf-8",
    )
    return base / "stub"


@pytest.mark.parametrize("variable", PLUGIN_ROOT_VARS)
def test_standalone_copy_uses_the_helper_from_the_plugin_root(
    variable: str, tmp_path: Path, repo: Path
) -> None:
    script = _standalone_copy(tmp_path, "lib-absent")
    root = _plugin_root_with_stub_guard(tmp_path)

    result = _run(script, "helper.js", repo, **{variable: str(root)})

    assert (result.returncode, result.stderr) == (1, "Error: stub guard\n")


@pytest.mark.parametrize("variable", PLUGIN_ROOT_VARS)
def test_foreign_plugin_root_cannot_replace_the_installed_helper(
    variable: str, tmp_path: Path, repo: Path
) -> None:
    root = _plugin_root_with_stub_guard(tmp_path)

    result = _run(SCRIPT, "helper.js", repo, **{variable: str(root)})

    assert result.returncode == 0, result.stderr


def test_script_near_the_filesystem_root_does_not_crash(repo: Path) -> None:
    """A copy with fewer than four parents has no plugin root above it."""
    code = (
        "import sys; from pathlib import Path; path, target = sys.argv[1:3]; "
        "source = Path(path).read_text(encoding='utf-8'); "
        "sys.argv = ['investigate.py', '--target', target, '--change', 'x']; "
        "scope = {'__name__': 'shallow', '__file__': str(Path(Path.cwd().anchor, 'i.py'))}; "
        "sys.modules['shallow'] = type(sys)('shallow'); "
        "exec(compile(source, path, 'exec'), scope); sys.exit(scope['main']())"
    )
    env = {key: value for key, value in os.environ.items() if key not in PLUGIN_ROOT_VARS}
    result = subprocess.run(
        [sys.executable, "-c", code, str(SCRIPT), "helper.js"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )

    assert result.returncode == 0, result.stderr


# Path traversal exit --------------------------------------------------------


@pytest.mark.parametrize("layout", ["installed", *STANDALONE_LAYOUTS])
@pytest.mark.parametrize("target", ["../secret.txt", "sub/../../secret.txt", "link/secret.txt"])
def test_traversal_target_exits_1_without_a_report(
    layout: str, target: str, tmp_path: Path, repo: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret\n", encoding="utf-8")
    try:
        (repo / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this host cannot create symlinks")
    script = SCRIPT if layout == "installed" else _standalone_copy(tmp_path, layout)

    result = _run(script, target, repo)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error: Path traversal attempt detected in target:")
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "target",
    ["helper.js", "missing.js", "a..b.js", "../x", "/etc/../x", "link/secret.txt", "{outside}"],
)
def test_standalone_guard_matches_the_shared_helper(
    target: str, tmp_path: Path, repo: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    target = target.format(outside=outside / "secret.txt")
    try:
        (repo / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this host cannot create symlinks")
    installed = _run(SCRIPT, target, repo)
    standalone = _run(_standalone_copy(tmp_path, "lib-absent"), target, repo)

    assert (standalone.returncode, standalone.stdout, standalone.stderr) == (
        installed.returncode,
        installed.stdout,
        installed.stderr,
    )


# Dependent search -----------------------------------------------------------


@pytest.mark.parametrize(
    "extension",
    ["js", "jsx", "ts", "tsx", "sh", "mjs", "cjs", "go", "rs", "java", "cs", "rb"]
    + ["md", "py", "ps1", "yml", "yaml"],
)
def test_dependents_include_source_files(extension: str, repo: Path) -> None:
    consumer = f"consumer.{extension}"
    (repo / consumer).write_text("uses helper\n", encoding="utf-8")
    _git(repo, "add", ".")

    result = _run(SCRIPT, "helper.js", repo)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["dependents"] == [consumer]


@pytest.mark.parametrize("form", ["helper.js", "./helper.js", "{repo}/helper.js"])
def test_dependents_never_list_the_target_itself(form: str, repo: Path) -> None:
    result = _run(SCRIPT, form.format(repo=repo), repo)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["dependents"] == []


@pytest.mark.parametrize("name", ["run-log.jsonl", "data.json", "unrelated.js"])
def test_dependents_exclude_data_files_and_non_references(name: str, repo: Path) -> None:
    text = "nothing here\n" if name == "unrelated.js" else '{"note": "helper"}\n'
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", ".")

    result = _run(SCRIPT, "helper.js", repo)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["dependents"] == []
