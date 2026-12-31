"""Every split leg of one run partitions from the same durations map (issue #7835)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from urllib.parse import parse_qs

import pytest

from scripts.ci import consecutive_breach as breach
from scripts.ci import run_pytest_partition as runner
from scripts.ci import split_durations_map as mod
from scripts.ci.consecutive_breach import PriorStateError
from scripts.ci.pytest_module_split import assign_modules, leg_of
from tests.ci.pytest_split_workflow_helpers import KEY_PREFIX, steps_using, workflow_jobs
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

RUN_CREATED = "2026-12-17T07:06:25Z"
MAP_A = "dbeaa6dce872"
MAP_B = "6b2f0f9898d4"
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3


def _cache(run: str, created_at: str, ref: str = "refs/heads/main") -> dict[str, str]:
    return {"key": f"{mod.KEY_PREFIX}{run}-1", "created_at": created_at, "ref": ref}


OLD = _cache("100", "2026-12-17T06:50:00.500000Z")
NEW = _cache("200", "2026-12-17T07:00:00.500000Z")
LATE = _cache("300", "2026-12-17T07:15:00.500000Z")


def _fetch(caches: list[dict[str, str]]):
    def fetch(endpoint: str) -> bytes:
        path, _, query = endpoint.partition("?")
        if path == "repos/o/r/actions/runs/42":
            return json.dumps({"created_at": RUN_CREATED}).encode()
        expect_equal(path, "repos/o/r/actions/caches")
        expect_equal(
            parse_qs(query),
            {
                "key": [mod.KEY_PREFIX],
                "ref": ["refs/heads/main"],
                "sort": ["created_at"],
                "direction": ["desc"],
                "per_page": ["100"],
            },
        )
        return json.dumps({"actions_caches": caches}).encode()

    return fetch


@pytest.fixture
def actions_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    output = tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    return output


def test_a_map_saved_while_the_legs_start_does_not_change_the_answer() -> None:
    early = mod.resolve_key("o/r", "42", _fetch([NEW, OLD]))
    late = mod.resolve_key("o/r", "42", _fetch([LATE, NEW, OLD]))
    expect_equal((early, late), (NEW["key"], NEW["key"]))


def test_the_listing_order_does_not_matter() -> None:
    expect_equal(mod.newest_key_before([OLD, LATE, NEW], RUN_CREATED), NEW["key"])


@pytest.mark.parametrize(
    "caches",
    [
        pytest.param([], id="no-cache"),
        pytest.param([LATE], id="only-a-later-map"),
        pytest.param([_cache("1", RUN_CREATED)], id="saved-in-the-same-instant"),
        pytest.param([_cache("9", OLD["created_at"], ref="refs/pull/7/merge")], id="not-main"),
        pytest.param([{**OLD, "key": "uv-cache-1"}], id="another-cache"),
    ],
)
def test_no_usable_map_gives_an_empty_key(caches: list[dict[str, str]]) -> None:
    expect_equal(mod.newest_key_before(caches, RUN_CREATED), "")


def test_resolve_writes_the_key_for_the_restore_step(
    actions_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mod, "resolve_key", lambda *_: NEW["key"])
    expect_equal(mod.main(["resolve"]), 0)
    expect_equal(actions_env.read_text(encoding="utf-8"), f"key={NEW['key']}\n")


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
    error: Exception,
    actions_env: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*_: str) -> str:
        raise error

    monkeypatch.setattr(mod, "resolve_key", fail)
    expect(mod.main(["resolve"]) == EXIT_EXTERNAL, "a failed lookup did not exit 3")
    expect(not actions_env.exists(), "a failed lookup wrote a step output")
    (line,) = capsys.readouterr().out.splitlines()
    expect(line.startswith("::error title=pytest-split::"), line)
    expect(type(error).__name__ in line and "Rerun the failed jobs" in line, line)


def test_missing_environment_is_a_config_error(
    actions_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_RUN_ID")
    expect(mod.main(["resolve"]) == EXIT_CONFIG, "a config error did not exit 2")
    expect(not actions_env.exists(), "a config error wrote a step output")


def _check(root: Path, digests: Sequence[str | None]) -> int:
    for partition, digest in zip(runner.split_names(), digests, strict=True):
        if digest is not None:
            (root / runner.leg_digest_name(partition)).write_text(digest, encoding="utf-8")
    return mod.main(["check", "--artifacts", str(root)])


@pytest.mark.parametrize("digest", [MAP_A, "missing"])
def test_one_map_passes_and_is_named(
    tmp_path: Path, digest: str, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_check(tmp_path, [f"{digest}\n"] * runner.SPLIT_COUNT), 0)
    out = capsys.readouterr().out
    expect(out.endswith(f"the same durations map: {digest}\n"), out)


@pytest.mark.parametrize(
    ("last", "named"),
    [
        pytest.param(f"{MAP_B}\n", MAP_B, id="another-map"),
        pytest.param("missing\n", "missing", id="no-map-restored"),
        pytest.param("", "no report", id="blank-report"),
        pytest.param(None, "no report", id="no-report"),
    ],
)
def test_a_leg_that_differs_fails_and_is_named(
    tmp_path: Path, last: str | None, named: str, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_check(tmp_path, [*[f"{MAP_A}\n"] * (runner.SPLIT_COUNT - 1), last]), 1)
    out = capsys.readouterr().out
    expect(f"{runner.split_names()[-1]}={named}." in out and "Rerun all jobs" in out, out)


def test_no_report_from_any_leg_fails(tmp_path: Path) -> None:
    expect_equal(_check(tmp_path, [None] * runner.SPLIT_COUNT), 1)


def test_two_maps_leave_a_module_on_no_leg_and_one_map_does_not() -> None:
    """The defect the check exists for, on the smallest map pair that shows it."""
    first = assign_modules({"a.py": 3.0, "b.py": 2.0}, 2)
    second = assign_modules({"a.py": 2.0, "b.py": 3.0}, 2)

    def owners(legs: list[dict[str, int]]) -> list[int]:
        return [
            sum(leg_of(module, homes, 2) == leg for leg, homes in enumerate(legs))
            for module in ("a.py", "b.py")
        ]

    expect_equal(owners([first, second]), [2, 0])
    expect_equal(owners([first, first]), [1, 1])


def test_the_key_prefix_matches_the_save_step() -> None:
    expect_equal(mod.KEY_PREFIX, KEY_PREFIX)


def test_the_resolver_runs_before_the_restore_on_the_split_legs() -> None:
    steps = workflow_jobs()["test"]["steps"]
    (restore,) = steps_using("test", "actions/cache/restore")
    (resolve,) = [s for s in steps if s.get("id") == "durations-map"]
    expect(steps.index(resolve) < steps.index(restore), "the restore runs before the resolver")
    expect_equal(resolve["if"], "startsWith(matrix.partition, 'split-') && env.ACT != 'true'")
    expect_equal(resolve["env"], {"GH_TOKEN": "${{ github.token }}"})
    expect("split_durations_map.py resolve" in resolve["run"], resolve["run"])
    expect("continue-on-error" not in resolve, "a failed lookup would not stop the leg")
    expect(restore["with"]["fail-on-cache-miss"], "a cache miss would not stop the leg")


def test_every_retry_fits_in_the_step_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Otherwise the step dies before it prints which jobs to rerun."""
    timeouts: list[float] = []

    def answer(_: str, timeout: float) -> bytes:
        timeouts.append(timeout)
        return json.dumps({"created_at": NEW["created_at"], "actions_caches": []}).encode()

    monkeypatch.setattr(mod, "gh_fetch", answer)
    mod.resolve_key("o/r", "1")
    backoff = breach.FETCH_BACKOFF_SECONDS * sum(range(1, breach.FETCH_ATTEMPTS))
    worst = sum(breach.FETCH_ATTEMPTS * timeout + backoff for timeout in timeouts)
    (resolve,) = [s for s in workflow_jobs()["test"]["steps"] if s.get("id") == "durations-map"]
    expect(0 < worst < 60 * resolve["timeout-minutes"], f"the lookups can take {worst} s")


def test_the_test_job_token_stays_read_only() -> None:
    expect_equal(workflow_jobs()["test"]["permissions"], {"contents": "read", "actions": "read"})


def test_the_check_blocks_the_required_job() -> None:
    jobs = workflow_jobs()
    steps = jobs["coverage"]["steps"]
    (check,) = [s for s in steps if "split_durations_map.py check" in str(s.get("run"))]
    (download,) = steps_using("coverage", "actions/download-artifact")
    expect(steps.index(download) < steps.index(check), "the check runs before the download")
    expect(check["run"].endswith(f"--artifacts {download['with']['path']}"), check["run"])
    expect(not {"if", "continue-on-error"} & set(check), "the check can be skipped")
    expect("coverage" in jobs["test-result"]["needs"], "the required job ignores coverage")
