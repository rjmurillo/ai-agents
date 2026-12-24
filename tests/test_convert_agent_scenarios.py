"""Tests for scripts/eval/convert_agent_scenarios.py (agent corpus, plugin eval migration)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import TypeVar

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts" / "eval"))
_SPEC = importlib.util.spec_from_file_location(
    "convert_agent_scenarios", _REPO / "scripts" / "eval" / "convert_agent_scenarios.py"
)
if not (_SPEC and _SPEC.loader):
    _MSG = "cannot load scripts/eval/convert_agent_scenarios.py"
    raise ImportError(_MSG)
conv = importlib.util.module_from_spec(_SPEC)
sys.modules["convert_agent_scenarios"] = conv
_SPEC.loader.exec_module(conv)

_T = TypeVar("_T")

MAPPED_FILES = 14
SOURCE_FILES = 18
SCENARIO_TOTAL = 151
RETIRED_TOTAL = 19
AGENT_COUNT = 11

PER_AGENT = {
    "analyst": 14, "architect": 8, "code-reviewer": 8, "code-simplifier": 8, "critic": 8,
    "implementer": 16, "orchestrator": 33, "pr-test-analyzer": 15, "qa": 8, "security": 11,
    "silent-failure-hunter": 3,
}  # fmt: skip

# Written out, not read from the converter: a change to the map must change this table too.
EXPECTED_SOURCES = {
    "analyst-scenarios.json": "analyst",
    "architect-scenarios.json": "architect",
    "code-reviewer-scenarios.json": "code-reviewer",
    "code-simplifier-scenarios.json": "code-simplifier",
    "critic-scenarios.json": "critic",
    "implementer-scenarios.json": "implementer",
    "orchestrator-scenarios.json": "orchestrator",
    "pr-test-analyzer-scenarios.json": "pr-test-analyzer",
    "qa-scenarios.json": "qa",
    "security-scenarios.json": "security",
    "silent-failure-hunter-scenarios.json": "silent-failure-hunter",
    "qa-approval-parity-scenarios.json": "qa",
    "qa-target-repo-verification-scenarios.json": "qa",
    "security-target-repo-verification-scenarios.json": "security",
}


def _expect(actual: _T, expected: _T, what: str) -> None:
    if actual != expected:
        pytest.fail(f"{what}: got {actual!r}, expected {expected!r}")


def _expect_in(needle: str, text: str, what: str) -> None:
    if needle not in text:
        pytest.fail(f"{what}: {needle!r} not found in {text!r}")


def _expect_absent(path: Path) -> None:
    if path.exists():
        pytest.fail(f"{path} exists, expected nothing written")


def test_the_source_map_is_pinned() -> None:
    _expect(conv.SOURCES, EXPECTED_SOURCES, "SOURCES")


def test_each_mapped_agent_file_names_its_map_value() -> None:
    """The host selects an agent by its `name` field; a different name runs unselected."""
    for agent in sorted(set(conv.SOURCES.values())):
        text = (_REPO / "src/claude/agents" / f"{agent}.md").read_text(encoding="utf-8")
        head = text.split("---")[1]
        names = [ln.split(":", 1)[1].strip() for ln in head.splitlines() if ln.startswith("name:")]
        _expect(names, [agent], f"name field of src/claude/agents/{agent}.md")


def test_the_exit_codes_are_pinned() -> None:
    """The other tests compare with these names, so the numbers are checked here once."""
    _expect((conv.EXIT_OK, conv.EXIT_FAILURE, conv.EXIT_CONFIG), (0, 1, 2), "exit codes")


def row(sid: str = "S1", **over: int) -> dict[str, str | int | list[str]]:
    base: dict[str, str | int | list[str]] = {
        "id": sid,
        "desc": "d",
        "input": "i",
        "rationale": "r",
        "verdict_options": ["A", "B"],
        "expected_verdict": "A",
    }
    return {**base, **over}


def make_repo(tmp_path: Path) -> Path:
    """A fake repo: each mapped source holds one scenario, each agent has a prompt file.

    Returns:
        The fake repo root.
    """
    repo = tmp_path / "repo"
    (repo / "tests/evals").mkdir(parents=True)
    (repo / "src/claude/agents").mkdir(parents=True)
    for name, agent in conv.SOURCES.items():
        write_source(repo, name, [row(name.split("-scenarios")[0])])
        (repo / "src/claude/agents" / f"{agent}.md").write_text("x", encoding="utf-8")
    return repo


def write_source(repo: Path, name: str, rows: list[dict[str, str | int | list[str]]]) -> None:
    body = json.dumps({"scenarios": rows})
    (repo / "tests/evals" / name).write_text(body, encoding="utf-8")


def tree(path: Path) -> list[str]:
    return sorted(p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file())


def test_reconcile_totals_and_per_agent_counts() -> None:
    cases, rows, failures = conv.convert_all(_REPO)
    _expect(failures, [], "failures")
    _expect(len(rows), SOURCE_FILES, "table rows")
    _expect(sum(r[2] for r in rows), SCENARIO_TOTAL, "scenario total")
    _expect(sum(r[3] for r in rows), SCENARIO_TOTAL, "case total")
    _expect(dict(Counter(case.skill for case in cases)), PER_AGENT, "cases per agent")
    _expect(len(cases), SCENARIO_TOTAL - RETIRED_TOTAL, "active cases")
    last = conv.reconcile(rows).splitlines()[-1]
    if not last.startswith(f"TOTAL ({SOURCE_FILES} files)"):
        pytest.fail(f"last reconcile line {last!r}, expected a {SOURCE_FILES} file total")


def test_case_ids_keep_the_verdict_prefix(tmp_path: Path) -> None:
    cases, _, _ = conv.convert_all(make_repo(tmp_path))
    unprefixed = [c.case_id for c in cases if not c.case_id.startswith("verdict-")]
    _expect(unprefixed, [], "case ids without the verdict- prefix")
    misplaced = [c.rel_dir for c in cases if c.rel_dir != f"{c.skill}/{c.case_id}"]
    _expect(misplaced, [], "rel_dir not <skill>/<case_id>")


def test_unknown_scenario_key_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "analyst-scenarios.json", [row("S1"), row("S2", surprise=1)])
    out = tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out)])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    _expect_in("unknown verdict keys", capsys.readouterr().err, "stderr")
    _expect_absent(out)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (json.dumps({"scenarios": [], "x": 1}), "unknown file keys ['x']"),
        ("not json", "cannot read"),
        (json.dumps({"rows": []}), "expected an object with a 'scenarios' list"),
        (json.dumps({"scenarios": [{"id": "S1"}, "S2", None]}), "scenarios [1, 2] are not objects"),
    ],
)
def test_a_bad_mapped_source_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str, message: str
) -> None:
    repo = make_repo(tmp_path)
    (repo / "tests/evals/analyst-scenarios.json").write_text(body, encoding="utf-8")
    out = tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out)])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    err = capsys.readouterr().err
    _expect_in("analyst-scenarios.json", err, "stderr")
    _expect_in(message, err, "stderr")
    _expect_absent(out)


def test_every_failure_is_printed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "analyst-scenarios.json", [row("S1", x=1)])
    write_source(repo, "critic-scenarios.json", [row("S1", y=1)])
    code = conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    err = capsys.readouterr().err
    _expect_in("analyst-scenarios.json", err, "stderr")
    _expect_in("critic-scenarios.json", err, "stderr")


def test_duplicate_case_id_inside_one_agent_fails(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "qa-scenarios.json", [row("S1")])
    write_source(repo, "qa-approval-parity-scenarios.json", [row("S1")])
    _, _, failures = conv.convert_all(repo)
    if not any("duplicate case qa/verdict-S1" in f for f in failures):
        pytest.fail(f"no duplicate-case failure in {failures!r}")
    code = conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    _expect_absent(tmp_path / "o")


def test_same_id_in_two_agents_is_not_a_duplicate(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "analyst-scenarios.json", [row("S1")])
    write_source(repo, "critic-scenarios.json", [row("S1")])
    _expect(conv.convert_all(repo)[2], [], "failures")


def retire(repo: Path, body: str) -> None:
    path = repo / conv.RETIRED_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_a_retired_case_is_not_converted_but_its_source_row_still_counts(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "critic-scenarios.json", [row("S1"), row("S2")])
    retire(repo, json.dumps({"retired": [{"case": "critic/verdict-S1"}]}))
    cases, rows, failures = conv.convert_all(repo)
    _expect(failures, [], "failures")
    _expect([c.rel_dir for c in cases if c.skill == "critic"], ["critic/verdict-S2"], "active")
    _expect(sum(r[3] for r in rows), MAPPED_FILES + 1, "converted source rows")


def test_a_retired_case_left_on_disk_fails_the_check(tmp_path: Path) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    write_source(repo, "critic-scenarios.json", [row("S1"), row("S2")])
    argv = ["--repo-root", str(repo), "--out", str(out)]
    _expect(conv.main(argv), conv.EXIT_OK, "write exit")
    retire(repo, json.dumps({"retired": [{"case": "critic/verdict-S1"}]}))
    _expect(conv.main([*argv, "--check"]), conv.EXIT_FAILURE, "check exit")


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (json.dumps({"retired": [{"case": "critic/verdict-GONE"}]}), "no source for critic"),
        ("not json", "cannot read"),
        (json.dumps({"rows": []}), "cannot read"),
        (json.dumps({"retired": [{"id": "S1"}]}), "cannot read"),
        (json.dumps({"retired": ["critic/verdict-S1"]}), "cannot read"),
    ],
)
def test_a_bad_retired_file_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str, message: str
) -> None:
    repo = make_repo(tmp_path)
    retire(repo, body)
    out = tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out)])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    _expect_in(message, capsys.readouterr().err, "stderr")
    _expect_absent(out)


def test_missing_source_file_is_a_config_error(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "tests/evals/qa-scenarios.json").unlink()
    code = conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")])
    _expect(code, conv.EXIT_CONFIG, "exit code")


def test_missing_agent_file_is_a_config_error(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "src/claude/agents/critic.md").unlink()
    code = conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")])
    _expect(code, conv.EXIT_CONFIG, "exit code")


def test_a_file_outside_the_map_is_never_read(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "tests/evals/other-team-scenarios.json").write_text("not json", encoding="utf-8")
    cases, _, failures = conv.convert_all(repo)
    _expect(failures, [], "failures")
    _expect(len(cases), MAPPED_FILES, "case count")


def test_write_then_check_round_trips_and_ignores_non_case_entries(tmp_path: Path) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    _expect(conv.main(["--repo-root", str(repo), "--out", str(out)]), conv.EXIT_OK, "write exit")
    (out / "run.py").write_text("x", encoding="utf-8")
    (out / "ledger.jsonl").write_text("{}\n", encoding="utf-8")
    (out / "_trust/cases").mkdir(parents=True)
    (out / "_trust/cases/p.md").write_text("x", encoding="utf-8")
    code = conv.main(["--repo-root", str(repo), "--out", str(out), "--check"])
    _expect(code, conv.EXIT_OK, "check exit")


def test_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out), "--dry-run"])
    _expect(code, conv.EXIT_OK, "exit code")
    _expect_in(f"TOTAL ({MAPPED_FILES} files)", capsys.readouterr().out, "stdout")
    _expect_absent(out)


@pytest.fixture
def committed_copy(tmp_path: Path) -> Path:
    out = tmp_path / "agents"
    shutil.copytree(_REPO / "evals/agents", out)
    return out


def check(out: Path) -> int:
    return int(conv.main(["--repo-root", str(_REPO), "--out", str(out), "--check"]))


def test_check_passes_on_the_committed_tree() -> None:
    _expect(check(_REPO / "evals/agents"), conv.EXIT_OK, "check exit")


def test_check_fails_on_a_changed_file(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = next(committed_copy.glob("qa/verdict-*/prompt.md"))
    target.write_text(target.read_text(encoding="utf-8") + "x\n", encoding="utf-8")
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in(f"changed: qa/{target.parent.name}/prompt.md", capsys.readouterr().out, "stdout")


def test_check_fails_on_a_missing_file(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = next(committed_copy.glob("critic/verdict-*/graders/judge.md"))
    target.unlink()
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in("missing: critic/", capsys.readouterr().out, "stdout")


def test_check_fails_on_an_extra_case_directory(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (committed_copy / "analyst/verdict-ZZ").mkdir()
    (committed_copy / "analyst/verdict-ZZ/prompt.md").write_text("x", encoding="utf-8")
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in("extra: analyst/verdict-ZZ/prompt.md", capsys.readouterr().out, "stdout")


def test_check_fails_on_an_agent_directory_outside_the_map(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (committed_copy / "devops/verdict-S1").mkdir(parents=True)
    (committed_copy / "devops/verdict-S1/prompt.md").write_text("x", encoding="utf-8")
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in("extra: devops/verdict-S1/prompt.md", capsys.readouterr().out, "stdout")


def test_check_fails_on_a_loose_file_in_an_agent_directory(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (committed_copy / "qa/prompt.md").write_text("x", encoding="utf-8")
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in("extra: qa/prompt.md", capsys.readouterr().out, "stdout")


def test_check_fails_on_changed_line_endings(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = next(committed_copy.glob("qa/verdict-*/prompt.md"))
    target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in(f"changed: qa/{target.parent.name}/prompt.md", capsys.readouterr().out, "stdout")


def _is_gate_input(path: str) -> bool:
    """Check whether the gate reads *path*.

    Returns:
        True for `<agent>/split.json`.
    """
    agent, _, rest = path.partition("/")
    return bool(agent) and rest == "split.json"


def test_check_ignores_the_split_file_directly_under_an_agent(
    committed_copy: Path,
) -> None:
    (committed_copy / "qa/split.json").write_text("{}", encoding="utf-8")
    _expect(check(committed_copy), conv.EXIT_OK, "check exit")


def test_check_fails_on_a_split_file_inside_a_case_directory(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    case = next(committed_copy.glob("qa/verdict-*"))
    (case / "split.json").write_text("{}", encoding="utf-8")
    _expect(check(committed_copy), conv.EXIT_FAILURE, "check exit")
    _expect_in(f"extra: qa/{case.name}/split.json", capsys.readouterr().out, "stdout")


def test_committed_tree_equals_converter_output() -> None:
    cases, _, _ = conv.convert_all(_REPO)
    expected = conv.expected_files(cases)
    _expect(conv.drift(expected, conv.disk_files(_REPO / "evals/agents")), [], "drift")
    _expect(len({p.split("/")[0] for p in expected}), AGENT_COUNT, "agent directories")
    on_disk = tree(_REPO / "evals/agents")
    stray = [
        p
        for p in on_disk
        if p.endswith(".json")
        and not p.startswith("_trust")
        and not _is_gate_input(p)
        and not p.endswith("/reason-signal.json")
    ]
    _expect(stray, [], "json files outside _trust, other than gate inputs and signals")


def archive_sources(repo: Path, names: list[str]) -> None:
    """Move the named sources from `tests/evals/` to the archive, as the migration did."""
    archive = repo / conv.ARCHIVE_DIR
    archive.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.move(str(repo / "tests/evals" / name), str(archive / name))


def test_archive_dir_is_pinned() -> None:
    _expect(conv.ARCHIVE_DIR, "evals/_archive/agent-scenarios-v1", "ARCHIVE_DIR")


def test_the_real_corpus_lives_only_in_the_archive() -> None:
    archived = sorted(p.name for p in (_REPO / conv.ARCHIVE_DIR).glob("*-scenarios.json"))
    _expect(archived, sorted(EXPECTED_SOURCES), "archived files")
    live = [n for n in EXPECTED_SOURCES if (_REPO / "tests/evals" / n).exists()]
    _expect(live, [], "mapped files still under tests/evals")


def test_source_path_prefers_the_live_file_over_the_archive(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    name = "analyst-scenarios.json"
    (repo / conv.ARCHIVE_DIR).mkdir(parents=True)
    (repo / conv.ARCHIVE_DIR / name).write_text("not json", encoding="utf-8")
    _expect(conv.source_path(repo, name), repo / "tests/evals" / name, "source path")
    _expect(conv.convert_all(repo)[2], [], "failures")


def test_source_path_falls_back_to_the_archive(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    name = "analyst-scenarios.json"
    archive_sources(repo, [name])
    _expect(conv.source_path(repo, name), repo / conv.ARCHIVE_DIR / name, "source path")


def test_source_path_names_the_archive_when_neither_exists(tmp_path: Path) -> None:
    path = conv.source_path(make_repo(tmp_path), "ghost-scenarios.json")
    _expect(path, tmp_path / "repo" / conv.ARCHIVE_DIR / "ghost-scenarios.json", "source path")


def test_an_all_archived_repo_converts_like_a_live_one(tmp_path: Path) -> None:
    live = make_repo(tmp_path / "live")
    archived = make_repo(tmp_path / "archived")
    archive_sources(archived, list(conv.SOURCES))
    live_cases, live_rows, live_failures = conv.convert_all(live)
    cases, rows, failures = conv.convert_all(archived)
    _expect(failures, [], "failures")
    _expect(live_failures, [], "live failures")
    _expect(rows, live_rows, "table rows")
    _expect(conv.expected_files(cases), conv.expected_files(live_cases), "case files")


def test_a_half_archived_repo_still_converts_every_file(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    archive_sources(repo, ["analyst-scenarios.json", "qa-scenarios.json"])
    cases, rows, failures = conv.convert_all(repo)
    _expect(failures, [], "failures")
    _expect(len(rows), MAPPED_FILES, "table rows")
    _expect(len(cases), MAPPED_FILES, "case count")


def test_an_archived_repo_writes_then_checks_clean(tmp_path: Path) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    archive_sources(repo, list(conv.SOURCES))
    _expect(conv.main(["--repo-root", str(repo), "--out", str(out)]), conv.EXIT_OK, "write exit")
    code = conv.main(["--repo-root", str(repo), "--out", str(out), "--check"])
    _expect(code, conv.EXIT_OK, "check exit")


def test_a_bad_archived_source_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    archive_sources(repo, ["critic-scenarios.json"])
    (repo / conv.ARCHIVE_DIR / "critic-scenarios.json").write_text("not json", encoding="utf-8")
    out = tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out)])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    _expect_in("critic-scenarios.json", capsys.readouterr().err, "stderr")
    _expect_absent(out)


def test_a_source_missing_from_both_places_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    archive_sources(repo, ["qa-scenarios.json"])
    (repo / conv.ARCHIVE_DIR / "qa-scenarios.json").unlink()
    code = conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")])
    _expect(code, conv.EXIT_CONFIG, "exit code")
    _expect_in(f"{conv.ARCHIVE_DIR}/qa-scenarios.json", capsys.readouterr().err, "stderr")


def test_an_unmapped_archive_file_is_never_read(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    archive_sources(repo, list(conv.SOURCES))
    (repo / conv.ARCHIVE_DIR / "other-team-scenarios.json").write_text("x", encoding="utf-8")
    _, _, failures = conv.convert_all(repo)
    _expect(failures, [], "failures")
