"""Which `--mechanism-probe` results become an aggregate, and how `trust probe` scores it.

`mechanism_probe` scores only the cases present in the probe, so the runner stores a probe result
only when it is complete: `partial: false` and every case of the agent. The stored aggregate then
goes through the real `skillopt trust probe --agent` CLI. No test calls the host.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from tests.agent_probe_support import (
    CASES,
    host_result,
    load,
    make_repo,
    paid_probe,
    record_owner_reads,
    run,
)


@pytest.fixture
def owner_reads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, bool]]:
    """Give the owner read and record each check.

    Returns:
        The recorded `(agent, trust)` calls.
    """
    return record_owner_reads(monkeypatch)


@pytest.mark.usefixtures("owner_reads")
@pytest.mark.parametrize(
    "partial", [True, None, 0, "false"], ids=["partial", "does-not-say", "zero", "string"]
)
def test_a_partial_probe_result_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, partial: bool | int | str | None
) -> None:
    """A partial probe would score only the cases it ran, so it must not reach `trust probe`."""
    out = tmp_path / "work"
    out.mkdir()
    result = host_result(out, [False, False])
    if partial is None:
        del result["partial"]
    else:
        result["partial"] = partial
    code, _calls = paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL:
        pytest.fail(f"exit {code}, expected 3 for a partial probe result")
    if (out / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail("a partial probe result was stored as an aggregate")


@pytest.mark.usefixtures("owner_reads")
def test_a_probe_that_ran_fewer_cases_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An `--only` prune says `partial: false` but scores fewer cases, so it is refused too."""
    out = tmp_path / "work"
    out.mkdir()
    result = host_result(out, [False, False])
    result["cases"] = result["cases"][:1]
    code, _calls = paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL or (out / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail(f"exit {code}; a one-case probe of a three-case agent must store nothing")
    if "names 1 of the 3 cases of qa" not in capsys.readouterr().err:
        pytest.fail("the refusal does not name the case count")


@pytest.mark.usefixtures("owner_reads")
@pytest.mark.parametrize(
    "rename", ["critic.verdict-S1", None, ["x"]], ids=["other-agent", "no-name", "unhashable"]
)
def test_a_probe_with_a_case_name_the_agent_lacks_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rename: str | list[str] | None
) -> None:
    out = tmp_path / "work"
    out.mkdir()
    result = host_result(out, [False, False])
    result["cases"][0]["name"] = rename
    code, _calls = paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL or (out / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail(f"exit {code}; a probe case named {rename!r} must store nothing")


def test_a_directory_without_a_prompt_is_not_a_probe_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git keeps no empty directory, so the owner read cannot see one; it must not count."""
    repo = make_repo(tmp_path)
    (repo / "evals/agents/qa/scratch").mkdir()
    monkeypatch.setattr(run, "REPO", repo)
    result = host_result(tmp_path, [True, True])
    code = run.store_agent_aggregate(
        tmp_path / "result.json", [], 0, lambda _path: result, probe_agent="qa"
    )
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}; an empty directory under the agent changed the probe cases")


def test_the_probe_aggregate_is_written_from_the_object_the_check_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file is read once: a result that turns partial after the check cannot be stored."""
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    first = host_result(tmp_path, [False, False])
    reads: list[Path] = []

    def changing(path: Path) -> dict:
        reads.append(path)
        return first if len(reads) == 1 else {**first, "partial": True}

    code = run.store_agent_aggregate(tmp_path / "result.json", [], 0, changing, probe_agent="qa")
    if code != run.EXIT_OK or len(reads) != 1:
        pytest.fail(f"exit {code} after {len(reads)} read(s); expected one read and exit 0")
    stored = json.loads((tmp_path / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    if json.dumps(stored.get("partial")) != "false":
        pytest.fail(
            f"the stored aggregate is not the checked object: partial={stored.get('partial')}"
        )


@pytest.mark.usefixtures("owner_reads")
def test_a_partial_agent_pass_still_stores_its_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The partial refusal is probe-only: the evidence gate refuses a partial agent aggregate."""
    out = tmp_path / "work"
    out.mkdir()
    result = {**host_result(out, [True, True]), "partial": True}
    code, _calls = paid_probe(tmp_path, monkeypatch, result, probe=False)
    if code != run.EXIT_OK or not (out / run.aggregate.AGGREGATE_FILE).is_file():
        pytest.fail(f"exit {code}; a partial --agent pass must keep its aggregate and host code")


# --------------------------------------------------------------------------- #
# The aggregate is the input `trust probe --agent` scores
# --------------------------------------------------------------------------- #
def _baseline(directory: Path) -> Path:
    """Store a baseline aggregate the same way an `--agent` pass does.

    Returns:
        The stored aggregate path.
    """
    directory.mkdir(parents=True)
    host = host_result(directory, [True, True])
    (directory / "result.json").write_text(json.dumps(host), encoding="utf-8")
    reader = load("skills_run_probe_reader", "evals/skills/run.py").read_result
    if run.aggregate.write_agent_aggregate(directory, read_result=reader) != run.EXIT_OK:
        pytest.fail(f"baseline aggregate in {directory} was not written")
    return directory / run.aggregate.AGGREGATE_FILE


def _trust_probe(
    tmp_path: Path, files: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict]:
    """Run `skillopt trust probe --agent --case-prefix qa` on the stored files, as the README says.

    Returns:
        The command exit code and the report it prints.
    """
    manifest = tmp_path / "manifest.json"
    gated = {"gated": True}
    tasks = {"verdict-S1": gated, "verdict-S2": gated, "verdict-S3": gated}
    if tuple(tasks) != CASES:
        pytest.fail(f"manifest tasks {tuple(tasks)} differ from the staged cases {CASES}")
    manifest.write_text(json.dumps({"tasks": tasks}), "utf-8")
    a, b, probe = (str(f) for f in files)
    argv = ["trust", "probe", "--agent", "--case-prefix", "qa", "--manifest", str(manifest)]
    argv += ["--sample-a", a, "--sample-b", b, "--probe", probe]
    capsys.readouterr()
    code = run.aggregate.skillopt_module("skillopt").main(argv)
    printed = capsys.readouterr()
    try:
        return code, json.loads(printed.out)
    except json.JSONDecodeError:
        pytest.fail(f"trust probe printed no report: {printed.out!r} {printed.err!r}")


@pytest.mark.usefixtures("owner_reads")
@pytest.mark.parametrize(
    ("probe", "expected"),
    [
        (([False, False], True), (True, False)),
        (([True, True], True), (False, False)),
        (([False, False], False), (False, True)),
    ],
    ids=["agent-key-matters", "agent-key-no-effect", "unknown-runs-refuse"],
)
def test_mechanism_probe_scores_the_stored_probe_aggregate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    probe: tuple[list[bool], bool],
    expected: tuple[bool, bool],
) -> None:
    """The report the receipt stores as `trust.probe` comes from the skillopt CLI.

    *probe* is the pass flags of each probe run and whether the runs have traces.
    """
    out = tmp_path / "work"
    out.mkdir()
    result = host_result(out, probe[0], traces=probe[1])
    code, _calls = paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_OK:
        pytest.fail(f"probe pass exit {code}, expected 0")
    files = (_baseline(tmp_path / "base-a"), _baseline(tmp_path / "base-b"))
    code, report = _trust_probe(tmp_path, (*files, out / run.aggregate.AGGREGATE_FILE), capsys)
    if (report["passed"], report["refused"]) != expected:
        pytest.fail(f"report {report}, expected (passed, refused) {expected}")
    if code != (0 if expected[0] else 1):
        pytest.fail(f"trust probe exit {code} disagrees with passed={expected[0]}")
