"""Which `--probe` results become an aggregate.

`mechanism_probe` scores only the cases present in the probe, so the runner stores a probe result
only when it is complete: `partial: false` and every case of the agent. No test calls the host.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.test_agent_cases_run import REPO, _argv, _load, _repo, run

if TYPE_CHECKING:
    from pathlib import Path

HOST_FIXTURE = REPO / "tests/fixtures/agent_trust/agents-trust-1.result.json"
QA_CASES = ("qa.verdict-S1", "qa.verdict-S2")


def _result(out: Path) -> dict:
    """A complete host result for the qa cases, with one traced with-arm run per case.

    Returns:
        The host result object.
    """
    out.mkdir(parents=True, exist_ok=True)
    cases = []
    for name in QA_CASES:
        trace = out / f"{name}.jsonl"
        line = {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}}
        trace.write_text(json.dumps(line) + "\n", encoding="utf-8")
        run_row = {
            "graders": [{"name": "rx", "passed": True, "weight": 1, "scored": True}],
            "score": 1.0,
            "tracePath": str(trace),
        }
        cases.append(
            {
                "name": name,
                "graders": [{"name": "rx", "type": "regex"}],
                "arms": {"with": [run_row]},
            }
        )
    # The identity fields of the recorded host result, which the result reader checks.
    head = json.loads(HOST_FIXTURE.read_text(encoding="utf-8"))
    keys = ("schemaVersion", "claudeVersion", "startedAt")
    return {**{k: head[k] for k in keys}, "partial": False, "cases": cases}


def _paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: dict, *, probe: bool = True
) -> int:
    """Run a paid `--agent qa` pass, `--probe` by default, with the host replaced by a stub.

    Returns:
        The wrapper exit code.
    """
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")
    runner = _load("skills_run_probe_guard", "evals/skills/run.py")

    def fake_host(_cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        (out / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr=""), None

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    head = ("--agent", "qa", "--probe") if probe else ("--agent", "qa")
    return run.main([a for a in _argv(tmp_path, *head) if a != "--dry-run"])


def _stored(tmp_path: Path) -> bool:
    return (tmp_path / "work" / run.aggregate.AGGREGATE_FILE).is_file()


def test_a_complete_probe_result_is_stored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code = _paid(tmp_path, monkeypatch, _result(tmp_path / "traces"))
    if code != run.EXIT_OK or not _stored(tmp_path):
        pytest.fail(f"exit {code}; a complete probe result must be stored")


@pytest.mark.parametrize(
    "partial", [True, None, 0, "false"], ids=["partial", "does-not-say", "zero", "string"]
)
def test_a_partial_probe_result_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, partial: bool | int | str | None
) -> None:
    result = _result(tmp_path / "traces")
    if partial is None:
        del result["partial"]
    else:
        result["partial"] = partial
    code = _paid(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL or _stored(tmp_path):
        pytest.fail(f"exit {code}; a probe with partial={partial!r} must store nothing")


def test_a_probe_that_ran_fewer_cases_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An `--only` prune says `partial: false` but scores fewer cases, so it is refused too."""
    result = _result(tmp_path / "traces")
    result["cases"] = result["cases"][:1]
    code = _paid(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL or _stored(tmp_path):
        pytest.fail(f"exit {code}; a one-case probe of a two-case agent must store nothing")
    if "names 1 of the 2 cases of qa in 1 rows" not in capsys.readouterr().err:
        pytest.fail("the refusal does not name the case count")


@pytest.mark.parametrize(
    "rename",
    ["critic.verdict-S1", None, ["x"], {"a": 1}],
    ids=["other-agent", "no-name", "list", "dict"],
)
def test_a_probe_with_a_case_name_the_agent_lacks_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rename: str | list[str] | dict[str, int] | None
) -> None:
    result = _result(tmp_path / "traces")
    result["cases"][0]["name"] = rename
    code = _paid(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL or _stored(tmp_path):
        pytest.fail(f"exit {code}; a probe case named {rename!r} must store nothing")


@pytest.mark.parametrize(
    "extra",
    [{"name": "critic.verdict-S1"}, {"name": "qa.verdict-S1"}, {"name": ["x"]}, "row"],
    ids=["other-agent", "duplicate", "unhashable", "not-an-object"],
)
def test_a_probe_with_a_row_beside_the_full_case_set_gets_no_aggregate(
    tmp_path: Path, extra: dict[str, str | list[str]] | str
) -> None:
    """Every row reaches the writer, so a row beside the agent's cases is refused too."""
    result = _result(tmp_path / "traces")
    result["cases"].append(extra)
    reason = run.probes.probe_refusal(_repo(tmp_path), result, "qa")
    if reason != "names 2 of the 2 cases of qa in 3 rows":
        pytest.fail(f"reason {reason!r}; expected a refusal that counts the extra row")


@pytest.mark.parametrize("cases", [None, "x", {}], ids=["missing", "string", "object"])
def test_a_probe_whose_cases_is_not_a_list_gets_no_aggregate(
    tmp_path: Path, cases: str | dict[str, int] | None
) -> None:
    result = {**_result(tmp_path / "traces"), "cases": cases}
    if not run.probes.probe_refusal(_repo(tmp_path), result, "qa"):
        pytest.fail(f"cases={cases!r} was accepted")


def test_an_unusable_probe_result_gets_no_reader(tmp_path: Path) -> None:
    """The runner reader prints why it refused the file, so the guard adds no line."""
    reader = run.probes.probe_reader(
        _repo(tmp_path), tmp_path / "result.json", "qa", read_result=lambda _path: None
    )
    if reader is not None:
        pytest.fail("a result the runner could not read got a reader")


def test_a_directory_without_a_prompt_is_not_a_probe_case(tmp_path: Path) -> None:
    """Git keeps no empty directory, so the tree guards cannot see one; it must not count."""
    repo = _repo(tmp_path)
    (repo / "evals/agents/qa/scratch").mkdir()
    if run.probes.probe_refusal(repo, _result(tmp_path / "traces"), "qa"):
        pytest.fail("an empty directory under the agent changed the probe cases")


def test_the_probe_result_is_read_once(tmp_path: Path) -> None:
    """The writer gets the checked object, so a file that changes after the check is not read."""
    first = _result(tmp_path / "traces")
    reads: list[Path] = []

    def changing(path: Path) -> dict:
        reads.append(path)
        return first if len(reads) == 1 else {**first, "partial": True}

    reader = run.probes.probe_reader(
        _repo(tmp_path), tmp_path / "result.json", "qa", read_result=changing
    )
    if reader is None or reader(tmp_path / "result.json") is not first or len(reads) != 1:
        pytest.fail(f"{len(reads)} read(s); the writer must get the object the check read")


def test_a_partial_agent_pass_still_stores_its_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal is probe-only: `aggregate_stats` in `skill_rewrite_case_stats.py` refuses it."""
    result = {**_result(tmp_path / "traces"), "partial": True}
    code = _paid(tmp_path, monkeypatch, result, probe=False)
    if code != run.EXIT_OK or not _stored(tmp_path):
        pytest.fail(f"exit {code}; a partial --agent pass must keep its aggregate")


def test_an_agent_with_no_case_refuses_an_empty_probe(tmp_path: Path) -> None:
    """With no case to compare, an empty result would match an empty set and pass."""
    result = {**_result(tmp_path / "traces"), "cases": []}
    reason = run.probes.probe_refusal(_repo(tmp_path), result, "orphan")
    if reason != "has no case of orphan to compare":
        pytest.fail(f"reason {reason!r}; an agent with no case must refuse the probe")


@pytest.mark.parametrize(
    "arms",
    [{"with": []}, {}, None, {"with": "run"}],
    ids=["empty-with", "no-with", "no-arms", "with-not-a-list"],
)
def test_a_probe_case_with_no_with_arm_run_gets_no_aggregate(
    tmp_path: Path, arms: dict[str, list[str] | str] | None
) -> None:
    """A case that is present but has no with-arm run was not scored, so the probe is refused."""
    result = _result(tmp_path / "traces")
    result["cases"][0]["arms"] = arms
    reason = run.probes.probe_refusal(_repo(tmp_path), result, "qa")
    if reason != "has 1 cases with no with-arm run":
        pytest.fail(f"reason {reason!r}; a case with arms={arms!r} must be refused")


@pytest.mark.parametrize("text", [None, "{"], ids=["missing", "bad-json"])
def test_a_probe_pass_with_an_unusable_result_file_stores_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None
) -> None:
    """The paid path: a host that writes no result, or bad JSON, exits 3 with no aggregate."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")
    runner = _load("skills_run_probe_guard_unusable", "evals/skills/run.py")

    def fake_host(_cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        if text is not None:
            (out / "result.json").write_text(text, encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr=""), None

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    argv = [a for a in _argv(tmp_path, "--agent", "qa", "--probe") if a != "--dry-run"]
    code = run.main(argv)
    if code != run.EXIT_EXTERNAL or _stored(tmp_path):
        pytest.fail(f"exit {code}; an unusable probe result file must store nothing")
