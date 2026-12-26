"""check_duplicate_code.py against the real detector and a version 1 fork point."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from tests.validation.test_check_duplicate_code import (
    REPO_ROOT,
    _commit_base,
    _fake_jscpd,
    _repo,
    _run,
    _use_runner,
    gate,
)


class TestRealJscpd:
    """Exercise the pinned detector on authored files and an intentional mirror."""

    BLOCK = "".join(f"def f{i}(a, b):\n    return a * {i} + b - {i}\n\n" for i in range(12))

    @staticmethod
    def _real_runner() -> list[str]:
        """The locked jscpd command, or a clean skip when 'npm ci' has not run."""
        try:
            return gate.resolve_runner(REPO_ROOT)
        except gate.GateError:
            pytest.skip("locked jscpd is not installed (run 'npm ci --ignore-scripts')")

    def test_deleted_recorded_clone_is_stale_and_prune_clears_it(
        self, tmp_path, monkeypatch
    ) -> None:
        """--update-baseline rewrites to current clones only, so a removed clone is stale."""
        _use_runner(monkeypatch, self._real_runner())
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
        for name in ("first.py", "second.py"):
            (repo / "scripts" / name).write_text(self.BLOCK, encoding="utf-8")
        (repo / "scripts" / "other.py").write_text("print('x')\n" * 3, encoding="utf-8")
        assert gate.main([str(repo), "--init"]) == 0
        assert gate.main([str(repo)]) == 0
        (repo / "scripts" / "second.py").unlink()
        assert gate.main([str(repo)]) == 1
        assert gate.main([str(repo), "--prune"]) == 0
        assert gate.main([str(repo)]) == 0

    def test_injected_copy_is_caught_and_ignored_mirror_is_not(self, tmp_path, monkeypatch) -> None:
        _use_runner(monkeypatch, self._real_runner())
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "src" / "codex").mkdir(parents=True)
        shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
        (repo / "scripts" / "metrics_writer.py").write_text(self.BLOCK, encoding="utf-8")
        (repo / "src" / "codex" / "mirror.py").write_text(self.BLOCK, encoding="utf-8")
        bundled = repo / "src" / "claude" / "skills" / "spec" / "scripts"
        bundled.mkdir(parents=True)
        (bundled / "metrics_writer.py").write_text(self.BLOCK, encoding="utf-8")
        (repo / "scripts" / "other.py").write_text("print('x')\n" * 3, encoding="utf-8")
        assert gate.main([str(repo), "--init"]) == 0
        assert gate.main([str(repo)]) == 0
        (repo / "scripts" / "copy.py").write_text(self.BLOCK, encoding="utf-8")
        assert gate.main([str(repo)]) == 1
        (repo / "scripts" / "copy.py").unlink()
        authored = repo / ".claude" / "lib"
        authored.mkdir(parents=True)
        (authored / "hand_written.py").write_text(self.BLOCK, encoding="utf-8")
        assert gate.main([str(repo)]) == 1
        (authored / "hand_written.py").unlink()
        (bundled / "authored.py").write_text(self.BLOCK, encoding="utf-8")
        assert gate.main([str(repo)]) == 1


def _legacy(prints: dict[str, object]) -> str:
    return json.dumps({"version": 1, "fingerprints": prints})


class TestLegacyBase:
    """A version 1 fork point under a version 2 tree, with the real detector."""

    BASELINE = ".jscpd-baseline.json"

    def _migrating_repo(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, base_text: str
    ) -> Path:
        """Fork point: one recorded clone and ``base_text``. Tree: the migrated baseline."""
        _use_runner(monkeypatch, TestRealJscpd._real_runner())
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
        for name in ("first.py", "second.py"):
            (repo / "scripts" / name).write_text(TestRealJscpd.BLOCK, encoding="utf-8")
        (repo / self.BASELINE).write_text(base_text, encoding="utf-8")
        _commit_base(repo)
        self._regenerate(repo)
        return repo

    def _regenerate(self, repo: Path) -> None:
        (repo / self.BASELINE).unlink()
        assert gate.main([str(repo), "--init"]) == 0

    @staticmethod
    def _add_clone(repo: Path) -> None:
        block = TestRealJscpd.BLOCK.replace("*", "-").replace("def f", "def g")
        for name in ("third.py", "fourth.py"):
            (repo / "scripts" / name).write_text(block, encoding="utf-8")

    def test_passes_when_nothing_grew(self, tmp_path, monkeypatch, capsys) -> None:
        repo = self._migrating_repo(tmp_path, monkeypatch, _legacy({"old-hash": 1}))
        assert gate.main([str(repo), "--base-ref", "main"]) == 0
        assert "scanning that tree for the ceiling" in capsys.readouterr().out

    def test_new_clone_with_regenerated_baseline_fails(self, tmp_path, monkeypatch, capsys) -> None:
        repo = self._migrating_repo(tmp_path, monkeypatch, _legacy({"old-hash": 1}))
        self._add_clone(repo)
        self._regenerate(repo)
        assert gate.main([str(repo)]) == 0
        capsys.readouterr()
        assert gate.main([str(repo), "--base-ref", "main"]) == 1
        output = capsys.readouterr().out
        assert "The baseline may not grow" in output
        assert "third.py" in output
        assert "first.py" not in output

    def test_prune_only_shrinks(self, tmp_path, monkeypatch) -> None:
        repo = self._migrating_repo(tmp_path, monkeypatch, _legacy({"old-hash": 1}))
        before = (repo / self.BASELINE).read_text(encoding="utf-8")
        self._add_clone(repo)
        assert gate.main([str(repo), "--base-ref", "main", "--prune"]) == 1
        assert (repo / self.BASELINE).read_text(encoding="utf-8") == before
        for name in ("second.py", "third.py", "fourth.py"):
            (repo / "scripts" / name).unlink()
        assert gate.main([str(repo), "--base-ref", "main", "--prune"]) == 0
        saved = json.loads((repo / self.BASELINE).read_text(encoding="utf-8"))
        assert saved == {"version": 2, "fingerprints": {}}

    def test_branch_config_cannot_change_the_ceiling(self, tmp_path, monkeypatch, capsys) -> None:
        """The fork point's own config decides what its tree holds."""
        repo = self._migrating_repo(tmp_path, monkeypatch, _legacy({"old-hash": 1}))
        config = json.loads((repo / ".jscpd.json").read_text(encoding="utf-8"))
        config["ignore"] = []
        (repo / ".jscpd.json").write_text(json.dumps(config), encoding="utf-8")
        mirror = repo / "src" / "codex"
        mirror.mkdir(parents=True)
        (mirror / "mirror.py").write_text(TestRealJscpd.BLOCK, encoding="utf-8")
        self._regenerate(repo)
        capsys.readouterr()
        assert gate.main([str(repo), "--base-ref", "main"]) == 1
        assert "Ceiling: 1 clone(s) in that tree" in capsys.readouterr().out


class TestUntrustedLegacyBase:
    """Refusals that need no real detection, so they never skip."""

    @staticmethod
    def _gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, base_text: str, found: int) -> int:
        repo = _repo(tmp_path, {"a": found})
        (repo / ".jscpd-baseline.json").write_text(base_text, encoding="utf-8")
        _commit_base(repo)
        (repo / ".jscpd-baseline.json").write_text(
            gate.render_baseline({"a": found}), encoding="utf-8"
        )
        runner = _fake_jscpd(tmp_path, {"a": found})
        return _run(repo, runner, "--base-ref", "main", monkeypatch=monkeypatch)

    @pytest.mark.parametrize(
        ("base_text", "message"),
        [
            (_legacy({}), "holds 1 clones but its baseline allows 0"),
            (_legacy({"old-hash": 0}), "must map strings to positive integers"),
            ('{"version": 3, "fingerprints": {}}', "expected an object with version 2, found 3"),
            ('{"version": true, "fingerprints": {}}', "found True"),
            ("[]", "found None"),
            ("not json", "invalid JSON"),
        ],
    )
    def test_untrusted_base_is_config_error(
        self, base_text, message, tmp_path, monkeypatch, capsys
    ) -> None:
        assert self._gate(tmp_path, monkeypatch, base_text, 1) == 2
        assert message in capsys.readouterr().err

    @pytest.mark.parametrize(("found", "code"), [(2, 0), (3, 2)])
    def test_limit_counts_occurrences_not_fingerprints(
        self, found, code, tmp_path, monkeypatch, capsys
    ) -> None:
        """Three copies of one fingerprint exceed an allowance of two entries."""
        base = _legacy({"old-1": 1, "old-2": 1})
        assert self._gate(tmp_path, monkeypatch, base, found) == code
        assert ("holds 3 clones" in capsys.readouterr().err) is (code == 2)

    def test_scan_failure_names_the_fork_point(self, tmp_path) -> None:
        repo = _repo(tmp_path, {})
        _commit_base(repo)
        with pytest.raises(gate.GateError, match="scan of the tree at HEAD: jscpd exited 7") as exc:
            gate.scan_commit(repo, [sys.executable, "-c", "raise SystemExit(7)"], "HEAD")
        assert exc.value.code == 3

    @pytest.mark.parametrize("is_repo", [False, True])
    def test_unavailable_tree_is_external_error(self, is_repo, tmp_path) -> None:
        repo = _repo(tmp_path, {})
        if is_repo:
            _commit_base(repo)
        with pytest.raises(gate.GateError, match=r"cannot check out .* \(exit \d+\): \S") as exc:
            gate.scan_commit(repo, ["unused"], "0" * 40)
        assert exc.value.code == 3
