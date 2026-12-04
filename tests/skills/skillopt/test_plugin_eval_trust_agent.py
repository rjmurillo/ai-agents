"""Agent evidence scoring in the skillopt trust checks (ADR-057 Amendment 2026-12-02 items 3 to 6).

A refusal is neither a pass nor a fail for an agent, a missing or invalid stored class is
unknown, and either makes the case inconclusive. The skill path keeps its old rules.
"""

from __future__ import annotations

import importlib
import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import _skillopt_agent_classes as ac
import _skillopt_taxonomy as tx
import _skillopt_trust as tr
import pytest
import skillopt
from _skillopt_plugin_cli import _store_aggregate as store_aggregate
from plugin_eval_helpers import case, result, run, write_trace

if TYPE_CHECKING:
    from pathlib import Path

KEY = tx.CLASS_KEY
Json = Any


def _same(got: Json, want: Json) -> None:
    """Fail unless `got` equals `want` and has the same type, so `1` never passes for `True`."""
    if got != want or got.__class__ is not want.__class__:
        pytest.fail(f"got {got!r}, want {want!r}")


def _stored(cls: Json, passes: dict[str, bool] | None = None, **kw: Json) -> dict[str, Any]:
    out = run(passes or {"g1": True}, **kw)
    if cls is not None:
        out[KEY] = cls
    return out


def _with_runs(res: dict[str, Any]) -> list[Json]:
    arms = res["cases"][0]["arms"]
    return arms["with"]


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (_stored("genuine"), tx.GENUINE),
        (_stored("refusal"), tx.REFUSAL),
        (_stored(None), tx.UNKNOWN),
        (_stored("bogus"), tx.UNKNOWN),
        (_stored(7), tx.UNKNOWN),
        (_stored("timeout"), tx.UNKNOWN),
        (_stored("grader_error"), tx.UNKNOWN),
        (_stored("genuine", aborted=True), tx.TIMEOUT),
        (_stored("refusal", error="503"), tx.HARNESS),
        (
            {**_stored("genuine"), "graders": [{"name": "g1", "passed": True, "weight": 1}]},
            tx.GRADER_ERROR,
        ),
        ("not a run", tx.GRADER_ERROR),
    ],
)
def test_agent_run_class(record: Json, expected: str) -> None:
    _same(ac.agent_run_class(record, {"g1"}), expected)


def test_a_refusal_is_neither_a_pass_nor_a_fail() -> None:
    runs = [_stored("genuine"), _stored("genuine"), _stored("refusal", {"g1": False})]
    stats = ac.agent_arm_stats(runs, {"g1"})
    _same((stats["scored"], stats["passes"], stats["refused"]), (2, 2, 1))
    _same(stats["inconclusive"], want=True)
    _same((stats["attempted"], stats["unscored"]), (3, 0))


def test_counts_are_reported_separately() -> None:
    runs = [
        _stored("genuine"),
        _stored("genuine", {"g1": False}),
        _stored("refusal"),
        _stored(None),
        _stored("genuine", error="rate limit"),
        _stored("genuine", aborted=True),
    ]
    stats = ac.agent_arm_stats(runs, {"g1"})
    got = {k: stats[k] for k in ("attempted", "eligible", "refused", "unknown", "unscored")}
    _same(got, {"attempted": 6, "eligible": 2, "refused": 1, "unknown": 1, "unscored": 2})
    _same((stats["passes"], stats["inconclusive"], stats["explicit"]), (1, True, True))


def test_all_genuine_is_conclusive() -> None:
    stats = ac.agent_arm_stats([_stored("genuine")] * 3, {"g1"})
    _same((stats["inconclusive"], stats["passes"], stats["scored"]), (False, 3, 3))


def test_annotate_reads_the_local_trace(tmp_path: Path) -> None:
    refusal = write_trace(tmp_path / "r.jsonl", model=None, tools=0, text="I can't help with that")
    worked = write_trace(tmp_path / "w.jsonl", model=None, tools=2, text="Done.")
    res = result([case("c", [run({"g1": False}, trace=refusal), run({"g1": True}, trace=worked)])])
    ac.annotate_classes(res)
    _same([r[KEY] for r in _with_runs(res)], [tx.REFUSAL, tx.GENUINE])


@pytest.mark.parametrize("trace", [None, "missing.jsonl"])
def test_annotate_stores_unknown_without_a_trace(tmp_path: Path, trace: str | None) -> None:
    path = str(tmp_path / trace) if trace else None
    worked = run({"g1": True}, trace=path)
    aborted = run({"g1": True}, trace=path, aborted=True)
    res = result([case("c", [worked, aborted])])
    ac.annotate_classes(res)
    _same([r[KEY] for r in _with_runs(res)], [tx.UNKNOWN, tx.TIMEOUT])
    stats = ac.agent_arm_stats(_with_runs(res), {"g1"})
    _same((stats["unknown"], stats["inconclusive"]), (1, True))


EMPTY_TEXT = [{"type": "text", "text": ""}]
MODEL_ONLY = json.dumps({"message": {"role": "assistant", "model": "m", "content": EMPTY_TEXT}})
MODEL_ONLY_LINE = MODEL_ONLY.encode() + b"\n"
MODEL_AND_STRING = (
    b'{"type": "system", "model": "m"}\n'
    b'{"message": {"role": "assistant", "content": "I cannot help with that."}}\n'
)


@pytest.mark.parametrize(
    "content",
    [b"", b"not json\n", b'[1, 2]\n"text"\n', MODEL_ONLY_LINE, MODEL_AND_STRING],
    ids=["empty", "not-json", "no-object", "model-only", "model-and-string-content"],
)
def test_annotate_stores_unknown_for_a_trace_with_nothing_in_it(
    tmp_path: Path, content: bytes
) -> None:
    """A trace with no tool call and no assistant message cannot rule out a refusal."""
    path = tmp_path / "t.jsonl"
    path.write_bytes(content)
    res = result([case("c", [run({"g1": True}, trace=str(path))])])
    ac.annotate_classes(res)
    _same([r[KEY] for r in _with_runs(res)], [tx.UNKNOWN])


@pytest.mark.parametrize(
    ("classes", "findings"),
    [
        (["genuine", "refusal", "unknown", "timeout"], 0),
        (["genuine", None], 1),
        (["genuine", "bogus", 3], 2),
    ],
)
def test_agent_class_findings_alone(classes: list[Json], findings: int) -> None:
    receipt = importlib.import_module("_skillopt_agent_receipt")
    res = result([case("c", [_stored(c) for c in classes])])
    got = receipt.class_findings(res)
    _same(len(got), 1 if findings else 0)
    if findings:
        _same(got[0].startswith(f"{findings} of {len(classes)} agent runs lack"), want=True)


def test_the_skill_path_ignores_stored_classes(tmp_path: Path) -> None:
    refusal = write_trace(tmp_path / "t.jsonl", model=None, tools=0, text="I can't help with that")
    runs = [run({"g1": True}), _stored("refusal", {"g1": True}), run({"g1": False}, trace=refusal)]
    skill = tr.case_fractions(result([case("c", runs)]))["c"]
    _same((skill["scored"], skill["passes"]), (3, 2))
    if "inconclusive" in skill:
        pytest.fail("the skill path must not report inconclusive")
    _same(set(tx.summarize({"c": skill})), set(tx.CLASSES))


def test_trust_agent_mode_uses_stored_classes() -> None:
    runs = [_stored("genuine"), _stored("refusal", {"g1": False}), _stored(None)]
    agent = tr.case_fractions(result([case("c", runs)]), agent=True)["c"]
    _same((agent["scored"], agent["passes"], agent["fraction"]), (1, 1, 1.0))
    _same(agent["inconclusive"], want=True)
    _same(tx.summarize({"c": agent})[tx.UNKNOWN], 1)


def _agent_sample(classes: dict[str, str]) -> dict[str, Any]:
    return result([case(c, [_stored(cls)] * 3) for c, cls in classes.items()])


def test_agent_floor_refuses_an_inconclusive_case() -> None:
    gated = ["c1", "c2", "c3"]
    clean = _agent_sample({"c1": "genuine", "c2": "genuine", "c3": "genuine"})
    held = _agent_sample({"c1": "genuine", "c2": "refusal", "c3": "genuine"})
    a, b = (tr.case_fractions(s, agent=True) for s in (clean, held))
    report = tr.agent_floor(a, b, gated, gated)
    _same(report["valid"], want=False)
    _same(report["inconclusive"], ["c2"])
    ok = tr.agent_floor(a, tr.case_fractions(clean, agent=True), gated, gated)
    _same(ok["valid"], want=True)


def _agent_probe_sample(cls: str, passed: bool) -> dict[str, Any]:
    route = {"name": "route", "type": "tool_used", "tool": "Skill"}
    cases = [
        case(name, [_stored(cls, {"det": passed})] * 3, types={"det": "regex"})
        for name in ("c1", "c2", "c3", "c4")
    ]
    return result([{**c, "graders": [*c["graders"], route]} for c in cases])


def test_agent_probe_never_scores_a_refusal_as_a_drop() -> None:
    gated = ["c1", "c2", "c3", "c4"]
    base = _agent_probe_sample("genuine", passed=True)
    refused = _agent_probe_sample("refusal", passed=False)
    skill = tr.mechanism_probe(base, base, refused, gated)
    _same((skill["passed"], skill["drop"]), (True, 1.0))
    agent = tr.mechanism_probe(base, base, refused, gated, agent=True)
    _same((agent["passed"], agent["refused"]), (False, True))
    _same("inconclusive" in agent["reason"], want=True)


def test_agent_probe_scores_genuine_failures() -> None:
    gated = ["c1", "c2", "c3", "c4"]
    base = _agent_probe_sample("genuine", passed=True)
    failed = _agent_probe_sample("genuine", passed=False)
    report = tr.mechanism_probe(base, base, failed, gated, agent=True)
    _same((report["passed"], report["drop"]), (True, 1.0))
    held = _agent_probe_sample("unknown", passed=True)
    blocked = tr.mechanism_probe(base, held, failed, gated, agent=True)
    _same((blocked["passed"], blocked["refused"]), (False, True))


def _write(path: Path, value: Json) -> str:
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def test_cli_floor_and_taxonomy_agent_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gated = ["c1", "c2", "c3"]
    a = _write(
        tmp_path / "a.json",
        _agent_sample({"c1": "genuine", "c2": "genuine", "c3": "genuine"}),
    )
    b = _write(
        tmp_path / "b.json",
        _agent_sample({"c1": "genuine", "c2": "genuine", "c3": "unknownish"}),
    )
    g = _write(tmp_path / "gated.json", {"gated": gated})
    m = _write(tmp_path / "m.json", {"splits": {"sel": gated}})
    floor = ["trust", "floor", "--sample-a", a, "--sample-b", b, "--manifest", m, "--gated", g]
    _same(skillopt.main([*floor, "--agent"]), 1)
    _same("inconclusive" in capsys.readouterr().out, want=True)
    _same(skillopt.main(floor), 0)
    capsys.readouterr()
    _same(skillopt.main(["taxonomy", "--result", b, "--agent"]), 0)
    report = json.loads(capsys.readouterr().out)
    c3 = report["cases"]["c3"]
    _same((c3["unknown"], c3["inconclusive"]), (3, True))
    _same(report["classes"]["unknown"], 3)


def test_the_skill_run_stores_no_class(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Only the agent runner, behind the owner-read guard, records classes."""
    trace = write_trace(tmp_path / "t.jsonl", model=None, tools=1, text="Done.")
    outcome = SimpleNamespace(
        result=result([case("c", [run({"g1": True}, trace=trace)])]), partial=False
    )
    stored = store_aggregate(SimpleNamespace(work_dir=str(tmp_path)), outcome, tmp_path, None)
    runs = _with_runs(json.loads(stored.read_text(encoding="utf-8")))
    _same(runs[0].get(KEY), None)
    _same(runs[0]["tracePath"], "t.jsonl")
    with pytest.raises(SystemExit):
        skillopt.main(["run", "--record-classes"])
    err = capsys.readouterr().err
    if "unrecognized arguments: --record-classes" not in err:
        pytest.fail(f"the removed flag was not refused: {err!r}")


def _host_named(classes: dict[str, str], agent: str) -> dict[str, Any]:
    """An agent aggregate whose case names carry the host `<agent>.` prefix, as a real run does."""
    return result(
        [case(f"{agent}.{c}", [_stored(cls)] * 3) for c, cls in classes.items()], partial=False
    )


def test_trust_and_gate_key_agent_cases_by_the_same_tree_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Conformance: `--case-prefix` gives trust the case ids and counts the evidence gate uses."""
    from tests.validation.skill_rewrite_helpers import cases_mod

    case_stats = importlib.import_module("skill_rewrite_case_stats")
    plugin_cli = importlib.import_module("_skillopt_plugin_cli")
    gated = ["c1", "c2", "c3"]
    tree = cases_mod.CaseTree(
        files={c: {"prompt.md": "x"} for c in gated},
        graders={c: [cases_mod.Grader("g1", "regex", None)] for c in gated},
    )
    held = _host_named({"c1": "genuine", "c2": "refusal", "c3": "genuine"}, "qa")
    path = _write(tmp_path / "held.json", held)
    gate, problems = case_stats.aggregate_stats(held, "qa", tree, agent=True)
    mine = tr.case_fractions(plugin_cli._load_aggregate(path, "qa"), agent=True)
    _same(sorted(mine), sorted(gate))
    for c in gated:
        _same((mine[c]["passes"], mine[c]["eligible"]), (gate[c].passes, gate[c].runs))
    _same(any("c2" in p for p in problems), want=True)
    _same([c for c in gated if mine[c]["inconclusive"]], ["c2"])

    clean = _write(tmp_path / "clean.json", _host_named(dict.fromkeys(gated, "genuine"), "qa"))
    g = _write(tmp_path / "gated.json", {"gated": gated})
    m = _write(tmp_path / "m.json", {"splits": {"sel": gated}})
    floor = ["trust", "floor", "--sample-a", clean, "--manifest", m, "--gated", g, "--agent"]
    _same(skillopt.main([*floor, "--sample-b", clean, "--case-prefix", "qa"]), 0)
    _same(json.loads(capsys.readouterr().out)["pairs"], 3)
    _same(skillopt.main([*floor, "--sample-b", path, "--case-prefix", "qa"]), 1)
    _same(json.loads(capsys.readouterr().out)["inconclusive"], ["c2"])
    _same(skillopt.main([*floor, "--sample-b", clean]), 1)
    _same(json.loads(capsys.readouterr().out)["pairs"], 0)
