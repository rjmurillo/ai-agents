"""Tests for the arm, jail, fixture, and source-diff fixes of review round 1.

Nothing here touches the real cache or the network. Setup commands go through a fake
`wv_assets.run_setup`. Git runs only inside `tmp_path`.
"""

from __future__ import annotations

import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_assets
from evals.workflow_value.wv_types import HarnessError
from tests.evals.workflow_value_support import unmask_tmp
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

SHA = "a" * 40
DIGEST = "d1" * 32
MODEL = "claude-test-1"
PIN_VARS = (
    "CLAUDE_CODE_SUBAGENT_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
)
PIN_VERSION = wv_assets.PYTEST_PIN.partition("==")[2]


def _assets(tmp_path: Path) -> arms.Assets:
    home = tmp_path / "arms" / SHA
    for name in ("export", "lean/project-toolkit", "../../venv/bin"):
        (home / name).mkdir(parents=True, exist_ok=True)
    venv_bin = tmp_path / "venv" / "bin"
    return arms.Assets(
        commit=SHA,
        export=home / "export",
        lean_plugin=home / "lean" / "project-toolkit",
        lean_digest=DIGEST,
        python=str(venv_bin / "python"),
        venv_bin=venv_bin,
    )


# Tests of model pins (D1)


@pytest.mark.parametrize("arm", ["base", "toolkit", "lean", "aa"])
def test_claude_launch_pins_every_model_variable_to_the_run_model(
    arm: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "key")
    spec = arms.RunSpec(arm, MODEL, "high", "prompt", "ssh")
    launch = arms.claude_launch(spec, tmp_path, _assets(tmp_path))
    verify_equal([launch.env[name] for name in PIN_VARS], [MODEL] * len(PIN_VARS))


# Tests of per-arm binds (D2)


def _binds(tmp_path: Path, arm: str, monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    monkeypatch.setattr(shutil, "which", lambda _tool: None)
    unmask_tmp(monkeypatch, tmp_path)
    return arms.jail_binds(_assets(tmp_path), arm)


@pytest.mark.parametrize("arm", ["base", "aa"])
def test_jail_binds_of_base_and_aa_hold_no_plugin_tree(
    arm: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binds = _binds(tmp_path, arm, monkeypatch)
    verify(tmp_path / "venv" in binds)
    verify(not any(path.is_relative_to(tmp_path / "arms") for path in binds))


def test_jail_binds_of_toolkit_add_the_export_and_not_the_lean_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binds = _binds(tmp_path, "toolkit", monkeypatch)
    home = tmp_path / "arms" / SHA
    verify(home / "export" in binds)
    verify(home / "lean" not in binds)
    verify(home not in binds)


def test_jail_binds_of_lean_add_the_lean_folder_and_not_the_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binds = _binds(tmp_path, "lean", monkeypatch)
    home = tmp_path / "arms" / SHA
    verify(home / "lean" in binds)
    verify(home / "export" not in binds)


def test_jail_binds_never_hold_the_folder_of_every_arm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for arm in ("base", "aa", "toolkit", "lean"):
        binds = _binds(tmp_path, arm, monkeypatch)
        verify(tmp_path / "arms" / SHA not in binds)
        verify(tmp_path / "venv" in binds)


def test_jail_binds_refuse_an_unknown_arm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(HarnessError, match="unknown arm sidecar"):
        _binds(tmp_path, "sidecar", monkeypatch)


# Tests of build_assets (D3)


def _tar_bytes() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name in ("src/claude/a.txt", "src/codex/a.txt", ".agents/plugins/a.txt"):
            info = tarfile.TarInfo(name)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    return buffer.getvalue()


class FakeSetup:
    """A stand-in for `wv_assets.run_setup` that records each command."""

    def __init__(self, *, version: str | None, after_install: str, corrupt: bool = False) -> None:
        self.records: list[tuple[list[str], dict[str, str] | None, Path | None]] = []
        self.version = version
        self.after_install = after_install
        self._archive = b"not a tar archive" if corrupt else _tar_bytes()

    @property
    def calls(self) -> list[list[str]]:
        """Return the argv of each recorded command.

        Returns:
            One argv per command.
        """
        return [argv for argv, _env, _cwd in self.records]

    def names(self) -> list[str]:
        """Return the first two words of each recorded command.

        Returns:
            One text per command.
        """
        return [" ".join(argv[:2]) for argv in self.calls]

    def __call__(
        self, argv: list[str], env: dict[str, str] | None = None, cwd: Path | None = None
    ) -> str:
        """Answer one setup command.

        Returns:
            The text the real command would print.

        Raises:
            HarnessError: When pytest is absent or a command is unknown.
        """
        self.records.append((argv, env, cwd))
        if argv[:2] == ["git", "rev-parse"]:
            return SHA + "\n"
        if argv[:2] == ["git", "archive"]:
            Path(argv[argv.index("-o") + 1]).write_bytes(self._archive)
            return ""
        if "build_lean_plugin.py" in argv[1]:
            (Path(argv[argv.index("--out") + 1]) / "project-toolkit").mkdir(parents=True)
            return json.dumps({"plugin_tree_sha256": DIGEST})
        if argv[:2] == ["uv", "venv"]:
            (Path(argv[-1]) / "bin").mkdir(parents=True)
            (Path(argv[-1]) / "bin" / "python").write_text("", encoding="utf-8")
            return ""
        if argv[:3] == ["uv", "pip", "install"]:
            self.version = self.after_install
            return ""
        if "-c" in argv and self.version is not None:
            return self.version + "\n"
        msg = f"unexpected command {argv}"
        raise HarnessError(msg)


def _build(
    tmp_path: Path, fake: FakeSetup, monkeypatch: pytest.MonkeyPatch, digest: str | None = None
) -> arms.Assets:
    monkeypatch.setattr(wv_assets, "run_setup", fake)
    return wv_assets.build_assets(tmp_path / "repo", "HEAD", tmp_path / "cache", lean_digest=digest)


def test_build_assets_extracts_with_the_archive_helper_and_runs_no_tar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeSetup(version=None, after_install=PIN_VERSION)
    assets = _build(tmp_path, fake, monkeypatch)
    verify("tar -xf" not in fake.names())
    verify((assets.export / "src" / "claude" / "a.txt").is_file())
    leftovers = [p.name for p in assets.export.parent.iterdir() if p.name.startswith(".export-")]
    verify_equal(leftovers, [])


def test_an_interrupted_export_is_not_trusted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeSetup(version=PIN_VERSION, after_install=PIN_VERSION, corrupt=True)
    with pytest.raises(HarnessError, match="export of"):
        _build(tmp_path, fake, monkeypatch)
    verify(not (tmp_path / "cache" / "arms" / SHA / "export").exists())


def test_a_partial_export_is_moved_aside_and_built_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    partial = tmp_path / "cache" / "arms" / SHA / "export" / "src" / "claude"
    partial.mkdir(parents=True)
    fake = FakeSetup(version=None, after_install=PIN_VERSION)
    assets = _build(tmp_path, fake, monkeypatch)
    verify((assets.export / ".agents" / "plugins" / "a.txt").is_file())
    verify((assets.export.parent / "export.old-1" / "src" / "claude").is_dir())


def test_a_whole_cache_is_accepted_without_a_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = FakeSetup(version=None, after_install=PIN_VERSION)
    _build(tmp_path, first, monkeypatch)
    second = FakeSetup(version=PIN_VERSION, after_install=PIN_VERSION)
    _build(tmp_path, second, monkeypatch)
    verify(not any(name in {"git archive", "uv venv", "uv pip"} for name in second.names()))
    verify(not any("build_lean_plugin.py" in " ".join(argv) for argv in second.calls))


def test_the_cached_interpreter_version_check_gets_only_its_setup_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-only")
    setup = FakeSetup(version=PIN_VERSION, after_install=PIN_VERSION)
    _build(tmp_path, setup, monkeypatch)
    probes = [env for argv, env, _ in setup.records if argv[-1] == wv_assets.VERSION_SNIPPET]
    verify(bool(probes), "asset setup must check the cached interpreter")
    verify(all(env and set(env) == {"PATH", "LANG"} for env in probes))


def test_another_pytest_version_in_the_venv_is_replaced_by_the_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeSetup(version=None, after_install=PIN_VERSION)
    _build(tmp_path, fake, monkeypatch)
    older = FakeSetup(version="8.0.0", after_install=PIN_VERSION)
    _build(tmp_path, older, monkeypatch)
    installs = [argv for argv in older.calls if argv[:3] == ["uv", "pip", "install"]]
    verify_equal([argv[-1] for argv in installs], [wv_assets.PYTEST_PIN])


def test_a_venv_that_keeps_another_pytest_after_the_install_fails_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeSetup(version="8.0.0", after_install="8.0.0")
    with pytest.raises(HarnessError, match=r"8\.0\.0"):
        _build(tmp_path, fake, monkeypatch)


def test_a_lean_digest_that_differs_names_both_digests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeSetup(version=PIN_VERSION, after_install=PIN_VERSION)
    with pytest.raises(HarnessError, match=f"{DIGEST}.*{'e' * 64}"):
        _build(tmp_path, fake, monkeypatch, digest="e" * 64)


def test_a_lean_digest_that_matches_builds_the_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeSetup(version=PIN_VERSION, after_install=PIN_VERSION)
    assets = _build(tmp_path, fake, monkeypatch, digest=DIGEST)
    verify_equal(assets.lean_digest, DIGEST)
