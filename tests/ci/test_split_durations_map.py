"""Every split leg of one run partitions from the same durations map (issue #7835)."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from scripts.ci import run_pytest_partition as runner
from scripts.ci import split_durations_map as mod
from scripts.ci.consecutive_breach import PriorStateError
from scripts.ci.pytest_module_split import assign_modules, leg_of
from tests.ci.pytest_split_workflow_helpers import KEY_PREFIX, steps_using, workflow_jobs

RUN_CREATED = "2026-12-17T07:06:25Z"


def _cache(run: str, created_at: str, ref: str = "refs/heads/main") -> dict[str, str]:
    return {"key": f"{mod.KEY_PREFIX}{run}-1", "created_at": created_at, "ref": ref}


OLD = _cache("100", "2026-12-17T06:50:00.500000Z")
NEW = _cache("200", "2026-12-17T07:00:00.500000Z")
LATE = _cache("300", "2026-12-17T07:15:00.500000Z")


def _fetch(caches: list[dict[str, str]]):
    def fetch(endpoint: str) -> bytes:
        path, _, query = endpoint.partition("?")
        if path == "repos/o/r/actions/caches":
            assert parse_qs(query) == {
                "key": [mod.KEY_PREFIX],
                "ref": ["refs/heads/main"],
                "sort": ["created_at"],
                "direction": ["desc"],
                "per_page": ["100"],
            }
            return json.dumps({"actions_caches": caches}).encode()
        assert endpoint == "repos/o/r/actions/runs/42"
        return json.dumps({"created_at": RUN_CREATED}).encode()

    return fetch


@pytest.fixture
def actions_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    output = tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    return output


class TestResolve:
    def test_a_map_saved_while_the_legs_start_does_not_change_the_answer(self) -> None:
        early = mod.resolve_key("o/r", "42", _fetch([NEW, OLD]))
        late = mod.resolve_key("o/r", "42", _fetch([LATE, NEW, OLD]))
        assert early == late == NEW["key"]

    def test_the_listing_order_does_not_matter(self) -> None:
        assert mod.newest_key_before([OLD, LATE, NEW], RUN_CREATED) == NEW["key"]

    def test_a_map_saved_in_the_same_instant_is_too_new(self) -> None:
        assert mod.newest_key_before([_cache("1", RUN_CREATED)], RUN_CREATED) == ""

    @pytest.mark.parametrize(
        "caches",
        [
            [],
            [LATE],
            [_cache("9", OLD["created_at"], ref="refs/pull/7/merge")],
            [{**OLD, "key": "uv-cache-1"}],
        ],
    )
    def test_no_usable_map_gives_an_empty_key(self, caches: list[dict[str, str]]) -> None:
        assert mod.newest_key_before(caches, RUN_CREATED) == ""

    def test_writes_the_key_for_the_restore_step(
        self, actions_env: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(mod, "resolve_key", lambda *_: NEW["key"])
        assert mod.main(["resolve"]) == 0
        assert actions_env.read_text(encoding="utf-8") == f"key={NEW['key']}\n"

    @pytest.mark.parametrize(
        "error",
        [
            PriorStateError("HTTP 502\nx"),
            KeyError("created_at"),
            ValueError("not JSON"),
            TypeError("not a map"),
        ],
    )
    def test_a_failed_lookup_stops_the_leg_so_a_rerun_repairs_it(
        self,
        error: Exception,
        actions_env: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def fail(*_: str) -> str:
            raise error

        monkeypatch.setattr(mod, "resolve_key", fail)
        assert mod.main(["resolve"]) == 3
        assert not actions_env.exists()
        (line,) = capsys.readouterr().out.splitlines()
        assert line.startswith("::error title=pytest-split::")
        assert type(error).__name__ in line
        assert "Rerun the failed jobs" in line

    def test_missing_environment_is_a_config_error(
        self, actions_env: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("GITHUB_RUN_ID")
        assert mod.main(["resolve"]) == 2
        assert not actions_env.exists()


class TestCheck:
    @staticmethod
    def _write(root: Path, digests: list[str]) -> None:
        for partition, digest in zip(runner.split_names(), digests, strict=True):
            (root / runner.leg_digest_name(partition)).write_text(digest, encoding="utf-8")

    def _run(self, root: Path) -> int:
        return mod.main(["check", "--artifacts", str(root)])

    @pytest.mark.parametrize("digest", ["dbeaa6dce872\n", "missing\n"])
    def test_one_map_passes_and_is_named(
        self, tmp_path: Path, digest: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._write(tmp_path, [digest] * 6)
        assert self._run(tmp_path) == 0
        assert capsys.readouterr().out.endswith(f"the same durations map: {digest}")

    @pytest.mark.parametrize("other", ["6b2f0f9898d4\n", "missing\n"])
    def test_two_maps_fail_and_name_the_legs(
        self, tmp_path: Path, other: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._write(tmp_path, ["dbeaa6dce872\n"] * 5 + [other])
        assert self._run(tmp_path) == 1
        out = capsys.readouterr().out
        assert f"split-6={other.strip()}" in out
        assert "Rerun all jobs" in out

    @pytest.mark.parametrize("blank", [True, False])
    def test_a_leg_without_a_report_fails(
        self, tmp_path: Path, blank: bool, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._write(tmp_path, ["dbeaa6dce872\n"] * 6)
        report = tmp_path / runner.leg_digest_name("split-2")
        report.write_text("", encoding="utf-8") if blank else report.unlink()
        assert self._run(tmp_path) == 1
        assert "split-2 reported no durations map" in capsys.readouterr().out


def test_two_maps_leave_a_module_on_no_leg_and_one_map_does_not() -> None:
    """The defect the check exists for, on the smallest map pair that shows it."""
    first = assign_modules({"a.py": 3.0, "b.py": 2.0}, 2)
    second = assign_modules({"a.py": 2.0, "b.py": 3.0}, 2)

    def owners(module: str, legs: list[dict[str, int]]) -> int:
        return sum(leg_of(module, homes, 2) == leg for leg, homes in enumerate(legs))

    assert [owners(m, [first, second]) for m in ("a.py", "b.py")] == [2, 0]
    assert [owners(m, [first, first]) for m in ("a.py", "b.py")] == [1, 1]


class TestWiring:
    def test_the_key_prefix_matches_the_save_step(self) -> None:
        assert mod.KEY_PREFIX == KEY_PREFIX

    def test_the_resolver_runs_before_the_restore_on_the_split_legs(self) -> None:
        steps = workflow_jobs()["test"]["steps"]
        (restore,) = steps_using("test", "actions/cache/restore")
        (resolve,) = [s for s in steps if s.get("id") == "durations-map"]
        assert steps.index(resolve) < steps.index(restore)
        assert resolve["if"] == "startsWith(matrix.partition, 'split-') && env.ACT != 'true'"
        assert resolve["env"] == {"GH_TOKEN": "${{ github.token }}"}
        assert "continue-on-error" not in resolve
        assert restore["with"]["fail-on-cache-miss"] is True
        assert "split_durations_map.py resolve" in resolve["run"]

    def test_the_test_job_token_stays_read_only(self) -> None:
        assert workflow_jobs()["test"]["permissions"] == {"contents": "read", "actions": "read"}

    def test_the_check_blocks_the_required_job(self) -> None:
        jobs = workflow_jobs()
        steps = jobs["coverage"]["steps"]
        (check,) = [s for s in steps if "split_durations_map.py check" in str(s.get("run", ""))]
        (download,) = steps_using("coverage", "actions/download-artifact")
        assert steps.index(download) < steps.index(check)
        assert check["run"].endswith(f"--artifacts {download['with']['path']}")
        assert not {"if", "continue-on-error"} & set(check)
        assert "coverage" in jobs["test-result"]["needs"]
