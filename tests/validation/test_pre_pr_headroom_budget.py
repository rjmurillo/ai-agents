"""Score the pre-push validation deadline under repeatable host pressure."""

from functools import partial
from pathlib import Path

import pytest

from scripts.ci.lefthook_budget_model import flatten, load_config, seconds
from scripts.validation import host_headroom, pre_pr_headroom


@pytest.mark.parametrize(
    ("pressure_clears_at", "validation_seconds"),
    [
        pytest.param(0, 110, id="quiet-host"),
        pytest.param(50, 235, id="pressure-clears-during-wait"),
        pytest.param(None, 300, id="sustained-pressure-300s"),
        pytest.param(None, 390, id="sustained-pressure-390s"),
        pytest.param(None, 455, id="sustained-pressure-455s"),
    ],
)
def test_validation_fits_after_headroom_wait(
    pressure_clears_at: int | None,
    validation_seconds: int,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    job = next(
        job
        for entry in load_config()["pre-push"]["jobs"]
        for job in flatten(entry)
        if job["name"] == "pre-pr-validation"
    )
    for key, value in job["env"].items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)
    monkeypatch.setattr(pre_pr_headroom.check_generated_staleness, "_PROCESS_START", 0.0)
    settings = host_headroom.Settings(slots=0, max_load=1.0, slot_dir=tmp_path)
    monkeypatch.setattr(host_headroom, "read_settings", lambda: settings)

    # Charge 15s of simulated launch time before the real admission loop starts.
    startup_seconds = 15.0
    elapsed = startup_seconds

    def sleep(delay: float) -> None:
        nonlocal elapsed
        elapsed += delay

    def load() -> float:
        if pressure_clears_at is not None and elapsed - startup_seconds >= pressure_clears_at:
            return 0.0
        return 2.0

    monkeypatch.setattr(
        pre_pr_headroom,
        "_heavy_stage_slot",
        partial(
            host_headroom.heavy_stage_slot,
            clock=lambda: elapsed,
            sleep=sleep,
            load=load,
            jitter=lambda _low, _high: 5.0,
        ),
    )
    with pre_pr_headroom.headroom_stage():
        if pressure_clears_at is not None:
            assert load() == 0.0, "validation started before transient pressure cleared"
        assert elapsed + validation_seconds < seconds(job["timeout"]), (
            f"only {seconds(job['timeout']) - elapsed:g}s left for {validation_seconds}s of work"
        )
